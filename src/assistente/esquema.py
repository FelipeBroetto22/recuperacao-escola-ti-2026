"""Validação por schema da resposta final do modelo."""

import json

from jsonschema import Draft202012Validator


def esquema_saida(projeto_id: int) -> dict:
    texto = {"type": "string", "minLength": 1}
    return {
        "type": "object",
        "properties": {
            "projeto_id": {"type": "integer", "const": projeto_id},
            "resumo": texto,
            "risco": {"enum": ["baixo", "medio", "alto"]},
            "justificativa": texto,
        },
        "required": ["projeto_id", "resumo", "risco", "justificativa"],
        "additionalProperties": False,
    }


def validar_saida(texto: str, projeto_id: int) -> tuple[dict | None, list[str]]:
    """Devolve (objeto, []) se válido, ou (None, erros)."""
    try:
        objeto = json.loads(texto)
    except (TypeError, ValueError):
        return None, ["a resposta não é um JSON"]
    erros = [
        f"{'.'.join(map(str, e.path)) or 'resposta'}: {e.message}"
        for e in Draft202012Validator(esquema_saida(projeto_id)).iter_errors(objeto)
    ]
    return (None, erros) if erros else (objeto, [])
