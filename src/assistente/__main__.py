"""Uso: docker compose run --rm assistente <id do projeto>

stdout recebe somente o JSON; logs, tokens e custo vão para stderr.
"""

import json
import logging
import os
import sys

from src.assistente.agente import ErroAssistente, analisar
from src.assistente.provedores import PROVEDORES, ErroProvedor

logger = logging.getLogger("conecta.assistente")


def main(argumentos: list[str], provedores: dict = PROVEDORES) -> int:
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s", force=True)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if len(argumentos) != 1 or not argumentos[0].isdecimal() or int(argumentos[0]) < 1:
        logger.error("uso: assistente <id do projeto>")
        return 2
    nome = os.environ.get("ASSISTENTE_PROVEDOR", "").strip() or "simulado"
    if nome not in provedores:
        logger.error("ASSISTENTE_PROVEDOR=%s não existe; opções: %s", nome, ", ".join(sorted(provedores)))
        return 2
    try:
        resultado = analisar(int(argumentos[0]), provedores[nome])
    except (ErroAssistente, ErroProvedor) as exc:
        logger.error("erro: %s", exc)
        return 1
    print(json.dumps(resultado, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
