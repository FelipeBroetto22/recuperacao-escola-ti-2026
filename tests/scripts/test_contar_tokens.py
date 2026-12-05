"""Item F: as três montagens e o cálculo de custo."""

import pytest

from scripts import contar_tokens as ct


def test_tokens_arredondam_para_cima():
    assert [ct.estimar_tokens(t) for t in ("", "a", "abcd", "abcde")] == [0, 1, 1, 2]


def test_todas_as_montagens_tem_a_tarefa_e_os_arquivos_certos():
    todos = ct.todos_os_arquivos(ct.RAIZ)
    for esperado in [*ct.REFERENCIADOS, *ct.REGRAS_E_SKILL, "docs/seguranca.md", "scripts/popular.py"]:
        assert esperado in todos
    assert not [a for a in todos if a.startswith(".git/") or "__pycache__" in a or a.endswith(".db") or a == ".env"]
    for arquivos in (todos, ct.REFERENCIADOS):
        assert ct.montar(arquivos).startswith(ct.TAREFA)


def test_custos_usam_a_variante():
    um, dois, tres = ct.comparar()
    assert dois["tokens"] < tres["tokens"] < um["tokens"]
    assert dois["usd_por_execucao"] == pytest.approx(dois["tokens"] * 0.30 / 1_000_000)
    assert dois["usd_por_mes"] == pytest.approx(dois["usd_por_execucao"] * 1800)
