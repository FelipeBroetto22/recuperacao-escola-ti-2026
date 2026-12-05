from fastapi.testclient import TestClient

from src.integracoes import gerar_assinatura_webhook
from src.mocks_servico import app


def test_cep_existente_inexistente_e_falha():
    with TestClient(app) as c:
        assert c.get("/saude").status_code == 200
        assert c.get("/ws/01001000/json/").json()["uf"] == "SP"
        assert c.get("/ws/99999999/json/").json() == {"erro": True}
        assert c.get("/ws/50000500/json/").status_code == 500


def test_webhook_exige_assinatura_valida(monkeypatch):
    monkeypatch.setenv("WEBHOOK_SECRET", "segredo-de-teste")
    corpo = b'{"a": 1}'
    with TestClient(app) as c:
        ruim = c.post("/hook", content=corpo, headers={"X-Webhook-Signature": "sha256=00"})
        assinatura = gerar_assinatura_webhook(corpo, "segredo-de-teste")
        bom = c.post("/hook", content=corpo, headers={"X-Webhook-Signature": assinatura})
    assert ruim.status_code == 401
    assert bom.status_code == 200
