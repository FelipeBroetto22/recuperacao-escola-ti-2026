"""Assistente (item D): fluxo com tool calling, validação, uma nova tentativa e custo."""

import json
import math
import os
import re
import subprocess
import sys

import pytest

from src.assistente import agente, provedores
from src.assistente.__main__ import main

VALIDA = {"projeto_id": 1, "resumo": "Projeto em andamento.", "risco": "baixo", "justificativa": "Sem pendências."}


def provedor_roteirizado(*textos):
    """Pede o relatório e depois devolve os textos dados, um por chamada."""
    chamadas = []
    fila = list(textos)

    def responder(system, mensagens, ferramentas):
        chamadas.append(list(mensagens))
        if not any(m["papel"] == "ferramenta" for m in mensagens):
            pedido = {"nome": "relatorio_projeto", "argumentos": {"projeto_id": 1}}
            return {"texto": None, "chamadas": [pedido], "tokens_entrada": 10, "tokens_saida": 5}
        return {"texto": fila.pop(0), "chamadas": [], "tokens_entrada": 10, "tokens_saida": 5}

    return responder, chamadas


@pytest.fixture
def ambiente(api, monkeypatch):
    monkeypatch.setenv("API_BASE_URL", api[0])
    monkeypatch.delenv("ASSISTENTE_PROVEDOR", raising=False)
    return api


def rodar_processo(api_url, *argumentos):
    env = {k: v for k, v in os.environ.items() if k != "ASSISTENTE_PROVEDOR"}
    return subprocess.run(
        [sys.executable, "-m", "src.assistente", *argumentos],
        capture_output=True,
        encoding="utf-8",
        env={**env, "API_BASE_URL": api_url},
        timeout=60,
    )


def test_stdout_so_tem_o_json_e_stderr_tem_tokens_e_custo(ambiente):
    url, projeto_id = ambiente
    primeira = rodar_processo(url, str(projeto_id))
    assert primeira.returncode == 0, primeira.stderr
    saida = json.loads(primeira.stdout)
    assert set(saida) == {"projeto_id", "resumo", "risco", "justificativa"}
    assert saida["projeto_id"] == projeto_id
    assert saida["risco"] in {"baixo", "medio", "alto"}
    assert primeira.stderr.count("tokens_entrada=") >= 2  # uma linha por chamada ao modelo
    assert "tokens_saida=" in primeira.stderr
    linhas = re.findall(r"tokens_entrada=(\d+) tokens_saida=(\d+) custo_usd=([\d.]+)", primeira.stderr)
    assert len(linhas) == 3  # duas chamadas e o total
    for entrada, gerados, custo in linhas:
        assert float(custo) == pytest.approx((int(entrada) * 0.30 + int(gerados) * 2.40) / 1_000_000, abs=1e-8)
    assert rodar_processo(url, str(projeto_id)).stdout == primeira.stdout  # determinístico


def test_projeto_inexistente_sai_com_erro_e_stdout_vazio(ambiente):
    resultado = rodar_processo(ambiente[0], "999999")
    assert resultado.returncode != 0
    assert resultado.stdout == ""
    assert "projeto_nao_encontrado" in resultado.stderr


def test_system_prompt_em_arquivo_com_dois_exemplos_e_dados_so_no_user_prompt(ambiente, capsys):
    system = agente.SYSTEM_PROMPT.read_text(encoding="utf-8")
    assert system.count("### Exemplo") >= 2
    assert "Horta Comunitaria" not in system
    responder, chamadas = provedor_roteirizado(json.dumps(VALIDA))
    assert main(["1"], {"simulado": responder}) == 0
    usuario = chamadas[0][0]["texto"]
    assert "Plantio comunitario com oficinas educativas" in usuario  # a descrição vai no user prompt
    devolvido = chamadas[1][-1]
    assert devolvido["papel"] == "ferramenta"
    assert devolvido["resultado"]["atividades_concluidas"] >= 3  # a aplicação executou a ferramenta


@pytest.mark.parametrize(
    "ruim",
    [
        "isto não é json",
        json.dumps({**VALIDA, "risco": "médio"}),
        json.dumps({**VALIDA, "extra": 1}),
        json.dumps({**VALIDA, "projeto_id": 2}),
        json.dumps({"projeto_id": 1}),
    ],
)
def test_saida_invalida_ganha_uma_nova_tentativa(ambiente, capsys, ruim):
    responder, chamadas = provedor_roteirizado(ruim, json.dumps(VALIDA))
    assert main(["1"], {"simulado": responder}) == 0
    assert json.loads(capsys.readouterr().out) == VALIDA
    assert len(chamadas) == 3


def test_saida_invalida_persistente_encerra_com_erro(ambiente, capsys):
    responder, chamadas = provedor_roteirizado("nada", "nada de novo", json.dumps(VALIDA))
    assert main(["1"], {"simulado": responder}) != 0
    assert capsys.readouterr().out == ""
    assert len(chamadas) == 3  # pedido da ferramenta, resposta e UMA nova tentativa


def test_resposta_sem_pedir_o_relatorio_e_invalida(ambiente, capsys):
    def direto(system, mensagens, ferramentas):
        return {"texto": json.dumps(VALIDA), "chamadas": [], "tokens_entrada": 1, "tokens_saida": 1}

    assert main(["1"], {"simulado": direto}) != 0
    assert capsys.readouterr().out == ""


def test_provedor_escolhido_por_variavel_com_simulado_como_padrao(ambiente, monkeypatch, capsys):
    assert set(provedores.PROVEDORES) == {"simulado", "gemini"}
    responder, chamadas = provedor_roteirizado(json.dumps(VALIDA))
    monkeypatch.setenv("ASSISTENTE_PROVEDOR", "gemini")
    assert main(["1"], {"gemini": responder}) == 0
    assert chamadas
    monkeypatch.setenv("ASSISTENTE_PROVEDOR", "outro")
    assert main(["1"]) != 0


def test_tokens_do_simulado_sao_caracteres_por_quatro_arredondados_para_cima():
    assert [provedores.estimar_tokens(t) for t in ("", "a", "abcd", "abcde")] == [0, 1, 1, 2]
    resposta = provedores.responder_simulado("s" * 9, [{"papel": "usuario", "texto": "projeto_id: 7"}], [])
    enviado = "s" * 9 + json.dumps([{"papel": "usuario", "texto": "projeto_id: 7"}], ensure_ascii=False) + "[]"
    assert resposta["tokens_entrada"] == math.ceil(len(enviado) / 4)


def test_custo_usa_os_precos_da_variante():
    assert agente.custo_usd(1_000_000, 0) == pytest.approx(0.30)
    assert agente.custo_usd(0, 1_000_000) == pytest.approx(2.40)


def test_gemini_sem_chave_falha_sem_usar_a_rede(ambiente, monkeypatch, capsys):
    monkeypatch.setenv("ASSISTENTE_PROVEDOR", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert main(["1"]) != 0
    saida = capsys.readouterr()
    assert saida.out == "" and "GEMINI_API_KEY" in saida.err


def test_gemini_monta_o_pedido_e_le_a_chamada_de_ferramenta(monkeypatch):
    enviados = []
    conteudo = {"role": "model", "parts": [{"functionCall": {"id": "c1", "name": "relatorio_projeto", "args": {"projeto_id": 1}}, "thoughtSignature": "abc"}]}

    class Resposta:
        status_code = 200

        def json(self):
            return {"candidates": [{"content": conteudo}], "usageMetadata": {"promptTokenCount": 11, "candidatesTokenCount": 3, "thoughtsTokenCount": 2}}

    def falso_post(url, **kwargs):
        enviados.append((url, kwargs))
        return Resposta()

    monkeypatch.setattr(provedores.httpx, "post", falso_post)
    monkeypatch.setenv("GEMINI_API_KEY", "chave-de-teste")
    ferramentas = [{"nome": "relatorio_projeto", "descricao": "d", "esquema": {"type": "object"}}]
    mensagens = [{"papel": "usuario", "texto": "oi"}]
    resposta = provedores.responder_gemini("regras", mensagens, ferramentas)
    assert resposta["chamadas"] == [{"nome": "relatorio_projeto", "argumentos": {"projeto_id": 1}, "id": "c1"}]
    assert (resposta["tokens_entrada"], resposta["tokens_saida"]) == (11, 5)
    url, kwargs = enviados[0]
    assert "chave-de-teste" not in url and kwargs["headers"]["x-goog-api-key"] == "chave-de-teste"

    mensagens += [
        {"papel": "modelo", "texto": None, "chamadas": resposta["chamadas"], "bruto": resposta["bruto"]},
        {"papel": "ferramenta", "nome": "relatorio_projeto", "id": "c1", "resultado": {"ok": 1}},
    ]
    provedores.responder_gemini("regras", mensagens, ferramentas)
    corpo = enviados[1][1]["json"]
    assert corpo["contents"][1] == conteudo  # devolvido sem alteração (thoughtSignature)
    assert corpo["contents"][2]["parts"][0]["functionResponse"] == {"id": "c1", "name": "relatorio_projeto", "response": {"ok": 1}}
