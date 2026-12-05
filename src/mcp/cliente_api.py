"""Único acesso do servidor MCP aos dados: a API HTTP (API_BASE_URL). Nunca o SQLite."""

import os

import httpx


def requisitar(metodo: str, caminho: str, *, json: dict | None = None, headers: dict | None = None) -> tuple[bool, dict]:
    """Devolve (sucesso, corpo). Em falha o corpo sempre tem o campo `code`."""
    base = os.environ.get("API_BASE_URL", "http://127.0.0.1:8137")
    try:
        with httpx.Client(base_url=base, timeout=10.0) as cliente:
            resposta = cliente.request(metodo, caminho, json=json, headers=headers)
        corpo = resposta.json()
    except (httpx.HTTPError, ValueError) as exc:
        return False, {"code": "api_indisponivel", "detail": f"Falha ao falar com a API: {type(exc).__name__}"}
    if resposta.is_success:
        return True, corpo
    if not isinstance(corpo, dict) or "code" not in corpo:
        return False, {"code": "erro_da_api", "status": resposta.status_code}
    return False, corpo
