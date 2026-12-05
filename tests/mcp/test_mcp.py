"""Servidor MCP (item C): protocolo real por stdio contra uma API HTTP real."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import socket
import subprocess
import sys
import threading
import time

import httpx
import pytest

from scripts.popular import popular


def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def subir(modulo: str, porta: int, env: dict, caminho_saude: str) -> subprocess.Popen:
    processo = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", modulo, "--port", str(porta), "--log-level", "warning"],
        env={**os.environ, **env},
    )
    for _ in range(200):
        try:
            if httpx.get(f"http://127.0.0.1:{porta}{caminho_saude}", timeout=1).status_code == 200:
                return processo
        except httpx.HTTPError:
            time.sleep(0.05)
    processo.kill()
    raise RuntimeError(f"{modulo} não subiu")


@pytest.fixture(scope="module")
def api(tmp_path_factory):
    porta_mocks, porta_api = porta_livre(), porta_livre()
    mocks = subir("src.mocks_servico:app", porta_mocks, {}, "/saude")
    servidor = subir(
        "src.app:app",
        porta_api,
        {
            "DATABASE_PATH": str(tmp_path_factory.mktemp("mcp") / "mcp.db"),
            "VIACEP_BASE_URL": f"http://127.0.0.1:{porta_mocks}/ws",
        },
        "/saude",
    )
    url = f"http://127.0.0.1:{porta_api}"
    with httpx.Client(base_url=url, timeout=10) as cliente:
        projeto_id = popular(cliente)
    yield url, projeto_id
    for processo in (servidor, mocks):
        processo.terminate()
        processo.wait(timeout=10)


@pytest.fixture
def espiao():
    """API falsa que só registra o que chegou: prova que não houve requisição."""
    recebidas = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            recebidas.append(self.path)
            self.send_response(500)
            self.end_headers()

        do_POST = do_GET

        def log_message(self, *args):
            return

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}", recebidas
    httpd.shutdown()
    httpd.server_close()


INICIALIZACAO = [
    {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "teste", "version": "1"},
        },
    },
    {"jsonrpc": "2.0", "method": "notifications/initialized"},
]


def chamar(id_: int, nome: str, argumentos: dict) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "method": "tools/call", "params": {"name": nome, "arguments": argumentos}}


def conversar(api_url: str, *mensagens: dict) -> dict:
    """Escreve tudo de uma vez, fecha a entrada e devolve as respostas por id."""
    entrada = "".join(json.dumps(m) + "\n" for m in [*INICIALIZACAO, *mensagens])
    saida = subprocess.run(
        [sys.executable, "-m", "src.mcp.servidor"],
        input=entrada,
        capture_output=True,
        encoding="utf-8",
        env={**os.environ, "API_BASE_URL": api_url},
        timeout=60,
    )
    assert saida.returncode == 0, saida.stderr
    respostas = [json.loads(linha) for linha in saida.stdout.splitlines()]  # stdout é só protocolo
    assert all(r["jsonrpc"] == "2.0" for r in respostas)
    return {r["id"]: r for r in respostas}


def conteudo(resposta: dict) -> dict:
    return json.loads(resposta["result"]["content"][0]["text"])


ATIVIDADE = {
    "titulo": "Mutirao de limpeza",
    "inicio": "2026-12-20T09:00:00-03:00",
    "voluntario": "Fabio Nunes",
    "horas_previstas_centesimos": 200,
    "chave_idempotencia": "mcp-teste-0001",
}


def test_initialize(api):
    respostas = conversar(api[0])
    assert respostas[1]["result"]["serverInfo"]["name"] == "conecta-comunidade"
    assert "tools" in respostas[1]["result"]["capabilities"]


def test_tools_list(api):
    ferramentas = {f["name"]: f for f in conversar(api[0], {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})[2]["result"]["tools"]}
    obrigatorios = {
        "consultar_parceiro": {"id"},
        "relatorio_projeto": {"projeto_id"},
        "registrar_atividade": {"projeto_id", *ATIVIDADE},
    }
    assert set(ferramentas) == set(obrigatorios)
    for nome, ferramenta in ferramentas.items():
        esquema = ferramenta["inputSchema"]
        assert esquema["additionalProperties"] is False
        assert set(esquema["required"]) == obrigatorios[nome]
        assert all("type" in p for p in esquema["properties"].values())
        assert ferramenta["description"]
    horas = ferramentas["registrar_atividade"]["inputSchema"]["properties"]["horas_previstas_centesimos"]
    assert (horas["minimum"], horas["maximum"], horas["multipleOf"]) == (25, 800, 25)


def test_tools_call_sucesso_e_ordem_das_chamadas(api):
    url, projeto_id = api
    respostas = conversar(
        url,
        chamar(2, "consultar_parceiro", {"id": 1}),
        chamar(3, "relatorio_projeto", {"projeto_id": projeto_id}),
        chamar(4, "registrar_atividade", {"projeto_id": projeto_id, **ATIVIDADE}),
        chamar(5, "relatorio_projeto", {"projeto_id": projeto_id}),
    )
    assert all(respostas[i]["result"]["isError"] is False for i in (2, 3, 4, 5))
    assert conteudo(respostas[2])["nome"] == "Associacao Horizonte"
    assert conteudo(respostas[4])["voluntario"] == "Fabio Nunes"
    # processadas uma de cada vez: o relatório pedido depois já vê a atividade
    assert conteudo(respostas[3]) != conteudo(respostas[5])


@pytest.mark.parametrize(
    "nome, argumentos",
    [
        ("consultar_parceiro", {}),
        ("consultar_parceiro", {"id": "1"}),
        ("consultar_parceiro", {"id": 0}),
        ("relatorio_projeto", {"projeto_id": 1, "extra": True}),
        ("relatorio_projeto", {"projeto_id": 1.0}),
        ("registrar_atividade", {"projeto_id": 1, **ATIVIDADE, "horas_previstas_centesimos": 24}),
        ("registrar_atividade", {"projeto_id": 1, **ATIVIDADE, "horas_previstas_centesimos": 825}),
        ("registrar_atividade", {"projeto_id": 1, **ATIVIDADE, "horas_previstas_centesimos": 110}),
        ("registrar_atividade", {"projeto_id": 1, **ATIVIDADE, "inicio": "2026-12-20T09:00:00"}),
        ("registrar_atividade", {"projeto_id": 1, **ATIVIDADE, "voluntario": "  a  "}),
        ("registrar_atividade", {"projeto_id": 1, **ATIVIDADE, "chave_idempotencia": "curta"}),
        ("registrar_atividade", {"projeto_id": 1, **ATIVIDADE, "inicio": "9999-12-31T23:00:00-03:00"}),
        ("registrar_atividade", {"projeto_id": 1, **ATIVIDADE, "inicio": "0001-01-01T00:00:00+03:00"}),
        ("apagar_tudo", {}),
    ],
)
def test_argumento_invalido_nao_gera_requisicao(espiao, nome, argumentos):
    url, recebidas = espiao
    resultado = conversar(url, chamar(2, nome, argumentos))[2]
    assert resultado["result"]["isError"] is True
    assert recebidas == []


def test_erro_da_api_traz_o_code(api):
    url, projeto_id = api
    respostas = conversar(
        url,
        chamar(2, "relatorio_projeto", {"projeto_id": 999999}),
        chamar(3, "consultar_parceiro", {"id": 999999}),
        chamar(4, "registrar_atividade", {"projeto_id": projeto_id, **ATIVIDADE, "chave_idempotencia": "mcp-teste-0002"}),
        chamar(5, "registrar_atividade", {"projeto_id": projeto_id, **ATIVIDADE, "chave_idempotencia": "mcp-teste-0002", "titulo": "Outro titulo"}),
    )
    esperado = {2: "projeto_nao_encontrado", 3: "parceiro_nao_encontrado", 5: "idempotencia_conflito"}
    for id_, code in esperado.items():
        assert respostas[id_]["result"]["isError"] is True
        assert conteudo(respostas[id_])["code"] == code


def test_api_fora_do_ar_nao_derruba_o_servidor():
    resultado = conversar(f"http://127.0.0.1:{porta_livre()}", chamar(2, "consultar_parceiro", {"id": 1}))[2]
    assert resultado["result"]["isError"] is True
    assert conteudo(resultado)["code"] == "api_indisponivel"
