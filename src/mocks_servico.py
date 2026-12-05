"""Serviço "mocks" do Compose: consulta de CEP e receptor de webhook, sem internet.

CEPs especiais (mesmos de src/mocks_locais.py):
  99999999 -> CEP inexistente ({"erro": true})
  50000500 -> falha do provedor (HTTP 500)
"""

import logging
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.integracoes import verificar_assinatura_webhook

logger = logging.getLogger("conecta.mocks")
app = FastAPI(title="Mocks Conecta Comunidade", version="1.0.0")


@app.get("/saude")
def saude():
    return {"status": "ok"}


@app.get("/ws/{cep}/json/")
def consultar_cep(cep: str):
    if len(cep) != 8 or not cep.isdigit():
        return JSONResponse(status_code=400, content={"erro": True})
    if cep == "99999999":
        return {"erro": True}
    if cep == "50000500":
        return JSONResponse(status_code=500, content={"erro": "falha simulada"})
    return {
        "cep": cep,
        "logradouro": "Praca da Comunidade",
        "bairro": "Centro",
        "localidade": "Sao Paulo",
        "uf": "SP",
    }


@app.post("/hook")
async def receber_webhook(request: Request):
    corpo = await request.body()
    assinatura = request.headers.get("X-Webhook-Signature", "")
    segredo = os.environ.get("WEBHOOK_SECRET", "")
    if not segredo or not verificar_assinatura_webhook(corpo, assinatura, segredo):
        logger.warning("Webhook recusado: assinatura invalida")
        return JSONResponse(status_code=401, content={"ok": False})
    return {"ok": True}
