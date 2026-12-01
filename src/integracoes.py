import logging
import os
import httpx

from src.regras import ErroDominio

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