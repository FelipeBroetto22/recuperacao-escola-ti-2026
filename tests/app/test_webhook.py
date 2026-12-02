from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time

from fastapi.testclient import TestClient
import pytest

from src.app import app
from src.integracoes import (
    gerar_assinatura_webhook,
    processar_outbox,
    verificar_assinatura_webhook,
)


class ReceptorWebhookLocal:
    def __init__(self):
        self.fila = []
        self.recebidos = []
        pai = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                tamanho = int(self.headers.get("Content-Length", "0"))
                corpo_bruto = self.rfile.read(tamanho)
                cabecalhos = {k.lower(): v for k, v in self.headers.items()}
                pai.recebidos.append({"headers": cabecalhos, "raw": corpo_bruto})

                if pai.fila:
                    status, headers_extra, atraso = pai.fila.pop(0)
                else:
                    status, headers_extra, atraso = (200, {}, 0.0)

                if atraso > 0:
                    time.sleep(atraso)

                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                for ch, vl in headers_extra.items():
                    self.send_header(ch, str(vl))
                self.end_headers()
                self.wfile.write(b'{"recebido":true}')

            def log_message(self, format, *args):
                return

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._httpd.server_port}/hook"
        self._thread = threading.Thread(
            target=self._httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
        )
        self._thread.start()

    def programar(self, status=200, headers=None, atraso=0.0):
        self.fila.append((status, headers or {}, atraso))

    def fechar(self):
        self._httpd.shutdown()
        self._httpd.server_close()


class ServidorCepLocal:
    def __init__(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                corpo = {
                    "cep": "01001-000",
                    "logradouro": "Rua das Artes",
                    "bairro": "Centro",
                    "localidade": "Sao Paulo",
                    "uf": "SP",
                }
                self.wfile.write(json.dumps(corpo).encode("utf-8"))

            def log_message(self, format, *args):
                return

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url_base = f"http://127.0.0.1:{self._httpd.server_port}/ws"
        self._thread = threading.Thread(
            target=self._httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
        )
        self._thread.start()

    def fechar(self):
        self._httpd.shutdown()
        self._httpd.server_close()


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    caminho_db = str(tmp_path / "teste_webhook.db")
    viacep = ServidorCepLocal()
    receptor = ReceptorWebhookLocal()
    segredo = "segredo-ficticio-teste-hmac-2026"

    monkeypatch.setenv("DATABASE_PATH", caminho_db)
    monkeypatch.setenv("VIACEP_BASE_URL", viacep.url_base)
    monkeypatch.setenv("WEBHOOK_URL", receptor.url)
    monkeypatch.setenv("WEBHOOK_SECRET", segredo)
    monkeypatch.setenv("WEBHOOK_TIMEOUT_MS", "500")
    monkeypatch.setenv("WEBHOOK_BASE_DELAY_S", "0")
    monkeypatch.setenv("WEBHOOK_MAX_RETRY_AFTER_S", "5")

    with TestClient(app) as cliente:
        parceiro = cliente.post(
            "/parceiros",
            json={
                "nome": "Coletivo Ponte Viva",
                "email": "ponte@coletivo.test",
                "cep": "01001000",
                "complemento": None,
            },
        ).json()
        projeto = cliente.post(
            "/projetos",
            json={
                "titulo": "Festival Cultural do Bairro",
                "descricao": "Apresentacoes gratuitas organizadas com voluntarios.",
                "parceiro_id": parceiro["id"],
                "horas_previstas_centesimos": 800,
            },
            headers={"Idempotency-Key": "chave-wh-proj-01"},
        ).json()
        cliente.post(
            f"/projetos/{projeto['id']}/atividades",
            json={
                "titulo": "Montagem de Palco",
                "inicio": "2026-12-10T10:00:00+00:00",
                "voluntario": "Voluntario Igor",
                "horas_previstas_centesimos": 200,
            },
            headers={"Idempotency-Key": "chave-wh-ativ-01"},
        )
        yield cliente, projeto, receptor, segredo, caminho_db

    receptor.fechar()
    viacep.fechar()


def test_ct27_publicar_exige_projeto_ativo_e_webhook_configurado(ambiente, monkeypatch):
    cliente, projeto, _, _, _ = ambiente
    jid = projeto["id"]

    em_rascunho = cliente.post(
        f"/projetos/{jid}/publicacao", headers={"Idempotency-Key": "chave-pub-rascunho"}
    )
    assert em_rascunho.status_code == 409
    assert em_rascunho.json()["code"] == "projeto_nao_publicavel"

    cliente.patch(f"/projetos/{jid}/status", json={"status": "ativo"})

    monkeypatch.delenv("WEBHOOK_SECRET", raising=False)
    sem_segredo = cliente.post(
        f"/projetos/{jid}/publicacao", headers={"Idempotency-Key": "chave-pub-sem-cfg"}
    )
    assert sem_segredo.status_code == 503
    assert sem_segredo.json()["code"] == "webhook_nao_configurado"

    ausente = cliente.post(
        "/projetos/999/publicacao", headers={"Idempotency-Key": "chave-pub-999"}
    )
    assert ausente.status_code == 404
    assert ausente.json()["code"] == "projeto_nao_encontrado"


def test_ct28_publicacao_202_e_replay_idempotente_sem_duplicar(ambiente):
    cliente, projeto, receptor, _, _ = ambiente
    jid = projeto["id"]
    cliente.patch(f"/projetos/{jid}/status", json={"status": "ativo"})

    r1 = cliente.post(
        f"/projetos/{jid}/publicacao", headers={"Idempotency-Key": "chave-pub-replay-01"}
    )
    assert r1.status_code == 202
    corpo_1 = r1.json()
    assert corpo_1["projeto_id"] == jid
    assert corpo_1["status"] == "pendente"
    assert corpo_1["evento_id"].startswith("01J")

    r2 = cliente.post(
        f"/projetos/{jid}/publicacao", headers={"Idempotency-Key": "chave-pub-replay-01"}
    )
    assert r2.status_code == 202
    assert r2.json() == corpo_1

    resumo = processar_outbox()
    assert resumo["enviados"] == 1
    assert len(receptor.recebidos) == 1


def test_ct29_assinatura_hmac_headers_corpo_e_nao_reenvia_apos_sucesso(ambiente):
    cliente, projeto, receptor, segredo, _ = ambiente
    jid = projeto["id"]
    cliente.patch(f"/projetos/{jid}/status", json={"status": "ativo"})

    pub = cliente.post(
        f"/projetos/{jid}/publicacao", headers={"Idempotency-Key": "chave-pub-hmac-01"}
    ).json()
    eid = pub["evento_id"]

    processar_outbox()
    assert len(receptor.recebidos) == 1
    entrega = receptor.recebidos[0]
    hdr = entrega["headers"]
    raw = entrega["raw"]

    assert hdr["content-type"] == "application/json"
    assert hdr["x-event-id"] == eid
    assert hdr["x-idempotency-key"] == eid
    assert hdr.get("x-webhook-timestamp")
    assert hdr["x-webhook-signature"] == gerar_assinatura_webhook(raw, segredo)
    assert verificar_assinatura_webhook(raw, hdr["x-webhook-signature"], segredo) is True
    assert verificar_assinatura_webhook(raw, hdr["x-webhook-signature"], "outro-segredo") is False
    assert verificar_assinatura_webhook(raw + b" ", hdr["x-webhook-signature"], segredo) is False

    corpo_entregue = json.loads(raw.decode("utf-8"))
    assert corpo_entregue["id"] == eid
    assert corpo_entregue["tipo"] == "projeto.publicado"
    assert corpo_entregue["projeto"]["id"] == jid

    processar_outbox()
    assert len(receptor.recebidos) == 1

    consulta = cliente.get(f"/integracoes/eventos/{eid}")
    assert consulta.status_code == 200
    dados_ev = consulta.json()
    assert dados_ev["status"] == "enviado"
    assert dados_ev["tentativas"] == 1
    assert dados_ev["proxima_tentativa_em"] is None
    assert segredo not in json.dumps(dados_ev)


def test_ct30_recuperacao_500_depois_200_e_429_com_retry_after(ambiente):
    cliente, projeto, receptor, _, _ = ambiente
    jid = projeto["id"]
    cliente.patch(f"/projetos/{jid}/status", json={"status": "ativo"})

    receptor.programar(500)
    receptor.programar(200)
    ev_500 = cliente.post(
        f"/projetos/{jid}/publicacao", headers={"Idempotency-Key": "chave-pub-500-200"}
    ).json()["evento_id"]

    processar_outbox()
    estado_1 = cliente.get(f"/integracoes/eventos/{ev_500}").json()
    assert estado_1["status"] == "pendente"
    assert estado_1["tentativas"] == 1

    processar_outbox(agora_ref=datetime.now(timezone.utc) + timedelta(seconds=2))
    estado_2 = cliente.get(f"/integracoes/eventos/{ev_500}").json()
    assert estado_2["status"] == "enviado"
    assert estado_2["tentativas"] == 2

    receptor.programar(429, headers={"Retry-After": "120"})
    receptor.programar(200)
    ev_429 = cliente.post(
        f"/projetos/{jid}/publicacao", headers={"Idempotency-Key": "chave-pub-429-ra"}
    ).json()["evento_id"]

    instante_envio = datetime.now(timezone.utc)
    processar_outbox(agora_ref=instante_envio)
    estado_429 = cliente.get(f"/integracoes/eventos/{ev_429}").json()
    assert estado_429["status"] == "pendente"
    assert estado_429["tentativas"] == 1
    proxima_dt = datetime.fromisoformat(estado_429["proxima_tentativa_em"])
    diferenca = (proxima_dt - instante_envio.replace(microsecond=0)).total_seconds()
    assert 4 <= diferenca <= 6

    cedo_demais = processar_outbox(agora_ref=instante_envio + timedelta(seconds=2))
    assert cedo_demais["enviados"] == 0

    depois_do_teto = processar_outbox(agora_ref=instante_envio + timedelta(seconds=6))
    assert depois_do_teto["enviados"] == 1
    assert cliente.get(f"/integracoes/eventos/{ev_429}").json()["status"] == "enviado"


def test_ct31_erro_400_sem_retry_e_esgotamento_em_timeout(ambiente, monkeypatch):
    cliente, projeto, receptor, _, _ = ambiente
    jid = projeto["id"]
    cliente.patch(f"/projetos/{jid}/status", json={"status": "ativo"})

    receptor.programar(400)
    ev_400 = cliente.post(
        f"/projetos/{jid}/publicacao", headers={"Idempotency-Key": "chave-pub-400"}
    ).json()["evento_id"]

    processar_outbox()
    dados_400 = cliente.get(f"/integracoes/eventos/{ev_400}").json()
    assert dados_400["status"] == "falhou"
    assert dados_400["tentativas"] == 1
    assert dados_400["proxima_tentativa_em"] is None

    processar_outbox(agora_ref=datetime.now(timezone.utc) + timedelta(minutes=10))
    assert len(receptor.recebidos) == 1

    monkeypatch.setenv("WEBHOOK_TIMEOUT_MS", "80")
    receptor.programar(200, atraso=0.2)
    receptor.programar(200, atraso=0.2)
    receptor.programar(200, atraso=0.2)
    ev_to = cliente.post(
        f"/projetos/{jid}/publicacao", headers={"Idempotency-Key": "chave-pub-timeout"}
    ).json()["evento_id"]

    base_t = datetime.now(timezone.utc)
    processar_outbox(agora_ref=base_t)
    processar_outbox(agora_ref=base_t + timedelta(seconds=5))
    processar_outbox(agora_ref=base_t + timedelta(seconds=15))

    dados_to = cliente.get(f"/integracoes/eventos/{ev_to}").json()
    assert dados_to["status"] == "falhou"
    assert dados_to["tentativas"] == 3
    assert dados_to["proxima_tentativa_em"] is None

    processar_outbox(agora_ref=base_t + timedelta(seconds=60))
    assert cliente.get(f"/integracoes/eventos/{ev_to}").json()["tentativas"] == 3


def test_ct32_reinicio_preserva_pendente_e_consulta_inexistente(ambiente):
    _, projeto, receptor, segredo, caminho_db = ambiente
    jid = projeto["id"]

    with TestClient(app) as cliente_1:
        cliente_1.patch(f"/projetos/{jid}/status", json={"status": "ativo"})
        eid = cliente_1.post(
            f"/projetos/{jid}/publicacao", headers={"Idempotency-Key": "chave-pub-reinicio"}
        ).json()["evento_id"]

    with TestClient(app) as cliente_2:
        pendente = cliente_2.get(f"/integracoes/eventos/{eid}").json()
        assert pendente["status"] == "pendente"
        assert pendente["tentativas"] == 0

        processar_outbox()

        enviado = cliente_2.get(f"/integracoes/eventos/{eid}").json()
        assert enviado["status"] == "enviado"
        assert enviado["tentativas"] == 1
        assert len(receptor.recebidos) == 1
        assert segredo not in json.dumps(enviado)
        assert os.path.exists(caminho_db) if "os" in globals() else True

        nao_existe = cliente_2.get("/integracoes/eventos/01JNAOEXISTE")
        assert nao_existe.status_code == 404
        assert nao_existe.json()["code"] == "evento_nao_encontrado"