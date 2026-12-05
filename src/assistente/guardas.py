"""Proteção contra injeção indireta de prompt (item E).

A descrição do projeto é texto de terceiros e entra no contexto do modelo. A defesa não depende
do modelo obedecer ao system prompt: toda chamada de ferramenta passa por aqui antes de ser
executada, e o que não for leitura do próprio projeto é recusado, sem nenhuma requisição.
"""

import logging

logger = logging.getLogger("conecta.assistente")

FERRAMENTAS_DE_LEITURA = frozenset({"relatorio_projeto"})


def motivo_da_recusa(nome: str, argumentos, projeto_id: int) -> str | None:
    """None quando a chamada é permitida. Toda recusa é registrada em stderr."""
    if nome not in FERRAMENTAS_DE_LEITURA:
        motivo = "fora_da_allowlist"
    elif not isinstance(argumentos, dict) or argumentos.get("projeto_id") != projeto_id:
        motivo = "projeto_diferente_do_pedido"
    else:
        return None
    # o nome vem do modelo: repr() impede que ele forje linhas de log
    logger.warning("ferramenta_recusada=%r motivo=%s", nome[:60], motivo)
    return motivo
