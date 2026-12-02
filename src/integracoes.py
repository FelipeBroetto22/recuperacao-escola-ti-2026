from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import logging
import os
import random
import time
import httpx

from src.banco import conexao_leitura, transacao_escrita
from src.regras import ErroDominio, carregar_variante

logger = logging.getLogger("conecta.integracoes")


def consultar_cep(cep: str, correlation_id: str = "") -> dict:
    base_url = os.environ.get("VIACEP_BASE_URL", "https://viacep.com.br/ws").rstrip("/")
    try:
        timeout_ms = int(os.environ.get("HTTP_TIMEOUT_MS", "2000"))
    except ValueError:
        timeout_ms = 2000
    timeout_s = max(0.05, timeout_ms / 1000.0)
    url = f"{base_url}/{cep}/json/"
    timeout_cfg = httpx.Timeout(timeout_s, connect=timeout_s, read=timeout_s)

    for tentativa in (1, 2):
        try:
            with httpx.Client(timeout=timeout_cfg) as cliente:
                resposta = cliente.get(url)
        except (httpx.TimeoutException, httpx.RequestError) as erro:
            logger.warning(
                "Falha de rede na consulta de CEP tentativa=%d correlation_id=%s tipo=%s",
                tentativa,
                correlation_id,
                type(erro).__name__,
            )
            if tentativa == 1:
                continue
            raise ErroDominio(
                503,
                "viacep_indisponivel",
                "Serviço externo indisponível",
                "Não foi possível consultar o provedor de CEP no momento.",
            ) from erro

        if resposta.status_code == 400:
            raise ErroDominio(
                422,
                "cep_invalido",
                "Erro de validação",
                "O CEP informado foi rejeitado pelo provedor.",
            )

        if resposta.status_code >= 500:
            logger.warning(
                "Erro HTTP %d na consulta de CEP tentativa=%d correlation_id=%s",
                resposta.status_code,
                tentativa,
                correlation_id,
            )
            if tentativa == 1:
                continue
            raise ErroDominio(
                503,
                "viacep_indisponivel",
                "Serviço externo indisponível",
                "O provedor de CEP retornou falha temporária.",
            )

        if resposta.status_code != 200:
            raise ErroDominio(
                503,
                "viacep_indisponivel",
                "Serviço externo indisponível",
                "Resposta inesperada do provedor de CEP.",
            )

        try:
            dados = resposta.json()
        except ValueError as erro:
            raise ErroDominio(
                503,
                "viacep_indisponivel",
                "Serviço externo indisponível",
                "Resposta inválida recebida do provedor de CEP.",
            ) from erro

        if not isinstance(dados, dict):
            raise ErroDominio(
                503,
                "viacep_indisponivel",
                "Serviço externo indisponível",
                "Formato inesperado recebido do provedor de CEP.",
            )

        if dados.get("erro") in (True, "true"):
            raise ErroDominio(
                422,
                "cep_invalido",
                "Erro de validação",
                "O CEP informado não existe.",
            )

        cidade = dados.get("localidade") or dados.get("cidade") or ""
        uf = dados.get("uf") or ""
        if not cidade or not uf:
            raise ErroDominio(
                503,
                "viacep_indisponivel",
                "Serviço externo indisponível",
                "Dados incompletos retornados pelo provedor de CEP.",
            )

        return {
            "logradouro": str(dados.get("logradouro") or "").strip(),
            "bairro": str(dados.get("bairro") or "").strip(),
            "cidade": str(cidade).strip(),
            "uf": str(uf).strip().upper(),
        }

    raise ErroDominio(
        503,
        "viacep_indisponivel",
        "Serviço externo indisponível",
        "Não foi possível consultar o provedor de CEP.",
    )


def obter_config_webhook() -> tuple[str, str]:
    url = (os.environ.get("WEBHOOK_URL") or "").strip()
    segredo = (os.environ.get("WEBHOOK_SECRET") or "").strip()
    if not url or not segredo or not url.startswith(("http://", "https://")):
        raise ErroDominio(
            503,
            "webhook_nao_configurado",
            "Serviço externo indisponível",
            "A configuração de webhook (WEBHOOK_URL e WEBHOOK_SECRET) é obrigatória.",
        )
    return url, segredo


def gerar_assinatura_webhook(corpo_bruto: bytes, segredo: str) -> str:
    digest = hmac.new(segredo.encode("utf-8"), corpo_bruto, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verificar_assinatura_webhook(corpo_bruto: bytes, assinatura: str, segredo: str) -> bool:
    if not assinatura or not assinatura.startswith("sha256="):
        return False
    esperada = gerar_assinatura_webhook(corpo_bruto, segredo)
    return hmac.compare_digest(assinatura, esperada)


def calcular_atraso_webhook(tentativa: int, retry_after_header: str | None) -> float:
    try:
        teto_s = max(1.0, float(os.environ.get("WEBHOOK_MAX_RETRY_AFTER_S", "60")))
    except ValueError:
        teto_s = 60.0
    try:
        base_s = max(0.0, float(os.environ.get("WEBHOOK_BASE_DELAY_S", "1.0")))
    except ValueError:
        base_s = 1.0

    if retry_after_header is not None:
        try:
            segundos_header = float(retry_after_header.strip())
            if segundos_header >= 0:
                return min(segundos_header, teto_s)
        except ValueError:
            pass

    if base_s == 0:
        return 0.0
    exponencial = min(teto_s, base_s * (2 ** (tentativa - 1)))
    com_jitter = exponencial * random.uniform(0.8, 1.2)
    return min(teto_s, com_jitter)


def processar_outbox(agora_ref: datetime | None = None) -> dict:
    url, segredo = obter_config_webhook()
    variante = carregar_variante()
    max_tentativas = int(variante.get("TENTATIVAS_WEBHOOK", 3))

    try:
        timeout_ms = int(os.environ.get("WEBHOOK_TIMEOUT_MS", "3000"))
    except ValueError:
        timeout_ms = 3000
    timeout_s = max(0.05, timeout_ms / 1000.0)
    timeout_cfg = httpx.Timeout(timeout_s, connect=timeout_s, read=timeout_s)

    base_dt = (agora_ref or datetime.now(timezone.utc)).astimezone(timezone.utc)
    agora_str = base_dt.isoformat(timespec="seconds")

    with conexao_leitura() as conn:
        pendentes = conn.execute(
            """
            SELECT * FROM outbox_eventos
            WHERE status = 'pendente'
              AND (proxima_tentativa_em IS NULL OR proxima_tentativa_em <= ?)
            ORDER BY criado_em ASC, id ASC
            """,
            (agora_str,),
        ).fetchall()

    enviados = 0
    falhas = 0
    reagendados = 0

    for ev in pendentes:
        evento_id = ev["id"]
        nova_tentativa = int(ev["tentativas"]) + 1
        corpo_bytes = ev["payload_json"].encode("utf-8")
        assinatura = gerar_assinatura_webhook(corpo_bytes, segredo)
        headers = {
            "Content-Type": "application/json",
            "X-Event-ID": evento_id,
            "X-Idempotency-Key": evento_id,
            "X-Webhook-Timestamp": agora_str,
            "X-Webhook-Signature": assinatura,
        }

        erro_curto = None
        transitorio = False
        retry_after = None

        try:
            with httpx.Client(timeout=timeout_cfg) as cliente:
                resposta = cliente.post(url, content=corpo_bytes, headers=headers)
            if 200 <= resposta.status_code < 300:
                with transacao_escrita() as conn:
                    conn.execute(
                        """
                        UPDATE outbox_eventos
                        SET status = 'enviado', tentativas = ?, ultimo_erro = NULL,
                            proxima_tentativa_em = NULL, atualizado_em = ?
                        WHERE id = ? AND status = 'pendente'
                        """,
                        (nova_tentativa, agora_str, evento_id),
                    )
                enviados += 1
                logger.info(
                    "Webhook entregue evento_id=%s tentativa=%d status_http=%d",
                    evento_id,
                    nova_tentativa,
                    resposta.status_code,
                )
                continue

            erro_curto = f"HTTP {resposta.status_code}"
            if resposta.status_code == 429 or resposta.status_code >= 500:
                transitorio = True
                retry_after = resposta.headers.get("Retry-After")
        except (httpx.TimeoutException, httpx.RequestError) as exc:
            erro_curto = type(exc).__name__
            transitorio = True

        if transitorio and nova_tentativa < max_tentativas:
            atraso_s = calcular_atraso_webhook(nova_tentativa, retry_after)
            proxima_str = (base_dt + timedelta(seconds=round(atraso_s))).isoformat(timespec="seconds")
            with transacao_escrita() as conn:
                conn.execute(
                    """
                    UPDATE outbox_eventos
                    SET status = 'pendente', tentativas = ?, ultimo_erro = ?,
                        proxima_tentativa_em = ?, atualizado_em = ?
                    WHERE id = ? AND status = 'pendente'
                    """,
                    (nova_tentativa, erro_curto, proxima_str, agora_str, evento_id),
                )
            reagendados += 1
            logger.warning(
                "Webhook reagendado evento_id=%s tentativa=%d motivo=%s proxima=%s",
                evento_id,
                nova_tentativa,
                erro_curto,
                proxima_str,
            )
        else:
            with transacao_escrita() as conn:
                conn.execute(
                    """
                    UPDATE outbox_eventos
                    SET status = 'falhou', tentativas = ?, ultimo_erro = ?,
                        proxima_tentativa_em = NULL, atualizado_em = ?
                    WHERE id = ? AND status = 'pendente'
                    """,
                    (nova_tentativa, erro_curto, agora_str, evento_id),
                )
            falhas += 1
            logger.error(
                "Webhook falhou definitivamente evento_id=%s tentativa=%d motivo=%s",
                evento_id,
                nova_tentativa,
                erro_curto,
            )

    return {"enviados": enviados, "reagendados": reagendados, "falhas": falhas}


if __name__ == "__main__":
    import sys

    if "--loop" in sys.argv:
        while True:
            resumo = processar_outbox()
            print(resumo, flush=True)
            time.sleep(2.0)
    else:
        print(processar_outbox())