from datetime import datetime, timezone
import json
from pathlib import Path
import re

PADRAO_EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")


class ErroDominio(Exception):
    def __init__(self, status: int, code: str, title: str, detail: str, slug: str | None = None):
        super().__init__(detail)
        self.status = status
        self.code = code
        self.title = title
        self.detail = detail
        self.slug = slug or code.replace("_", "-")


def carregar_variante() -> dict:
    caminho = Path(__file__).resolve().parent.parent / "variante" / "params.json"
    padrao = {
        "PORTA_API": 8109,
        "LIMITE_PAGINACAO": 10,
        "HORAS_LIMITE_ATIVIDADE": 8,
        "TENTATIVAS_WEBHOOK": 3,
    }
    if caminho.exists():
        with open(caminho, encoding="utf-8") as f:
            dados = json.load(f)
            padrao.update(dados)
    return padrao


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalizar_email(valor: str) -> str:
    limpo = valor.strip().lower()
    if len(limpo) > 254 or not PADRAO_EMAIL.match(limpo):
        raise ValueError("E-mail em formato invalido")
    return limpo


def envelope_paginacao(dados: list[dict], pagina: int, tamanho: int, total: int) -> dict:
    total_paginas = (total + tamanho - 1) // tamanho if total > 0 else 0
    return {
        "dados": dados,
        "paginacao": {
            "pagina": pagina,
            "tamanho": tamanho,
            "total": total,
            "total_paginas": total_paginas,
        },
    }