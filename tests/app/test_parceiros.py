from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import socket
import threading
import time

from fastapi.testclient import TestClient
import pytest

from src.app import app
from src.banco import inicializar_banco, transacao_escrita


class ServidorViaCepSimulado:
    def __init__(self):
        self.fila = []
        self.chamadas = 0
        servidor_pai = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                servidor_pai.chamadas += 1
                if servidor_pai.fila:
                    acao = servidor_pai.fila.pop(0)
                else:
                    acao = (
                        200,
                        {
                            "cep": "01001-000",
                            "logradouro": "Praca Central",
                            "bairro": "Centro",
                            "localidade": "Sao Paulo",
                            "uf": "SP",
                        },
                        0,
                    )
                status, corpo, atraso = acao
                if atraso > 0:
                    time.sleep(atraso)
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                if isinstance(corpo, (dict, list)):
                    self.wfile.write(json.dumps(corpo).encode("utf-8"))
                else:
                    self.wfile.write(str(corpo).encode("utf-8"))

            def log_message(self, format, *args):
                return

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url_base = f"http://127.0.0.1:{self._httpd.server_port}/ws"
        self._thread = threading.Thread(
            target=self._httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
        )
        self._thread.start()

    def programar(self, status=200, corpo=None, atraso=0.0):
        self.fila.append((status, corpo, atraso))

    def fechar(self):
        self._httpd.shutdown()
        self._httpd.server_close()


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    caminho_db = str(tmp_path / "teste_parceiros.db")
    viacep = ServidorViaCepSimulado()
    monkeypatch.setenv("DATABASE_PATH", caminho_db)
    monkeypatch.setenv("VIACEP_BASE_URL", viacep.url_base)
    monkeypatch.setenv("HTTP_TIMEOUT_MS", "500")
    with TestClient(app) as cliente:
        yield cliente, viacep, caminho_db
    viacep.fechar()


def payload_parceiro(**extras):
    base = {
        "nome": "Associacao Bairro Vivo",
        "email": "contato@bairrovivo.test",
        "cep": "01001000",
        "complemento": "Sala 12",
    }
    base.update(extras)
    return base


def test_ct05_saude_retorna_ok_e_correlation_id(ambiente):
    cliente, viacep, _ = ambiente
    resp = cliente.get("/saude")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "versao": "1.0.0"}
    assert resp.headers.get("X-Correlation-ID")
    assert viacep.chamadas == 0

    resp_eco = cliente.get("/saude", headers={"X-Correlation-ID": "corr-fixo-001"})
    assert resp_eco.headers["X-Correlation-ID"] == "corr-fixo-001"


def test_ct06_json_invalido_e_query_invalida_retornam_400_problem_details(ambiente):
    cliente, _, _ = ambiente
    resp_json = cliente.post(
        "/parceiros",
        content="{json quebrado",
        headers={"Content-Type": "application/json", "X-Correlation-ID": "corr-erro-json"},
    )
    assert resp_json.status_code == 400
    assert resp_json.headers["Content-Type"].startswith("application/problem+json")
    corpo = resp_json.json()
    for campo in ("type", "title", "status", "detail", "instance", "code", "correlation_id"):
        assert campo in corpo
    assert corpo["code"] == "json_invalido"
    assert corpo["correlation_id"] == "corr-erro-json"

    for query in ("?pagina=0", "?tamanho=51", "?ativo=talvez", "?pagina=abc"):
        resp_q = cliente.get(f"/parceiros{query}")
        assert resp_q.status_code == 400
        assert resp_q.json()["code"] == "parametro_invalido"


def test_ct07_criar_detalhar_parceiro_e_normalizar_email(ambiente):
    cliente, viacep, _ = ambiente
    resp = cliente.post("/parceiros", json=payload_parceiro(email="CONTATO@BairroVivo.Test"))
    assert resp.status_code == 201
    dados = resp.json()
    assert dados["id"] == 1
    assert dados["email"] == "contato@bairrovivo.test"
    assert dados["cidade"] == "Sao Paulo"
    assert dados["uf"] == "SP"
    assert dados["ativo"] is True
    assert viacep.chamadas == 1

    detalhe = cliente.get("/parceiros/1")
    assert detalhe.status_code == 200
    assert detalhe.json()["nome"] == "Associacao Bairro Vivo"

    ausente = cliente.get("/parceiros/999")
    assert ausente.status_code == 404
    assert ausente.json()["code"] == "parceiro_nao_encontrado"


def test_ct08_email_duplicado_sequencial_e_concorrente(ambiente):
    cliente, _, _ = ambiente
    r1 = cliente.post("/parceiros", json=payload_parceiro(email="unico@comunidade.test"))
    assert r1.status_code == 201
    r2 = cliente.post("/parceiros", json=payload_parceiro(email="UNICO@comunidade.test"))
    assert r2.status_code == 409
    assert r2.json()["code"] == "email_em_uso"

    barreira = threading.Barrier(2)
    respostas = []

    def criar_concorrente(nome):
        with TestClient(app) as c_local:
            barreira.wait()
            r = c_local.post(
                "/parceiros",
                json=payload_parceiro(nome=nome, email="corrida@comunidade.test"),
            )
            respostas.append(r)

    t1 = threading.Thread(target=criar_concorrente, args=("Coletivo Norte",))
    t2 = threading.Thread(target=criar_concorrente, args=("Coletivo Sul",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    codigos = sorted(r.status_code for r in respostas)
    assert codigos == [201, 409]
    erro_409 = [r.json() for r in respostas if r.status_code == 409][0]
    assert erro_409["code"] == "email_em_uso"


def test_ct09_viacep_cep_inexistente_e_400_nao_persistem(ambiente):
    cliente, viacep, _ = ambiente
    viacep.programar(200, {"erro": True})
    r_inexistente = cliente.post("/parceiros", json=payload_parceiro(email="a@teste.test"))
    assert r_inexistente.status_code == 422
    assert r_inexistente.json()["code"] == "cep_invalido"
    assert viacep.chamadas == 1

    viacep.programar(400, {"detalhe": "formato invalido"})
    r_400 = cliente.post("/parceiros", json=payload_parceiro(email="b@teste.test"))
    assert r_400.status_code == 422
    assert r_400.json()["code"] == "cep_invalido"
    assert viacep.chamadas == 2

    lista = cliente.get("/parceiros").json()
    assert lista["paginacao"]["total"] == 0


def test_ct10_viacep_json_invalido_timeout_conexao_e_retry_500(ambiente, monkeypatch):
    cliente, viacep, _ = ambiente

    viacep.programar(200, "<html>nao-eh-json</html>")
    r_json = cliente.post("/parceiros", json=payload_parceiro(email="j@teste.test"))
    assert r_json.status_code == 503
    assert r_json.json()["code"] == "viacep_indisponivel"

    monkeypatch.setenv("HTTP_TIMEOUT_MS", "80")
    viacep.programar(200, {"localidade": "SP"}, atraso=0.2)
    viacep.programar(200, {"localidade": "SP"}, atraso=0.2)
    r_timeout = cliente.post("/parceiros", json=payload_parceiro(email="t@teste.test"))
    assert r_timeout.status_code == 503
    assert r_timeout.json()["code"] == "viacep_indisponivel"
    monkeypatch.setenv("HTTP_TIMEOUT_MS", "500")

    viacep.chamadas = 0
    viacep.programar(500, {"erro": "interno"})
    viacep.programar(
        200,
        {
            "cep": "01001-000",
            "logradouro": "Rua Recuperada",
            "bairro": "Centro",
            "localidade": "Campinas",
            "uf": "SP",
        },
    )
    r_rec = cliente.post("/parceiros", json=payload_parceiro(email="ok@teste.test"))
    assert r_rec.status_code == 201
    assert r_rec.json()["cidade"] == "Campinas"
    assert viacep.chamadas == 2

    viacep.chamadas = 0
    viacep.programar(500, {"erro": "interno"})
    viacep.programar(500, {"erro": "interno"})
    r_500 = cliente.post("/parceiros", json=payload_parceiro(email="f@teste.test"))
    assert r_500.status_code == 503
    assert r_500.json()["code"] == "viacep_indisponivel"
    assert viacep.chamadas == 2

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    porta_fechada = sock.getsockname()[1]
    sock.close()
    monkeypatch.setenv("VIACEP_BASE_URL", f"http://127.0.0.1:{porta_fechada}/ws")
    r_conn = cliente.post("/parceiros", json=payload_parceiro(email="c@teste.test"))
    assert r_conn.status_code == 503
    assert r_conn.json()["code"] == "viacep_indisponivel"


def test_ct10_put_mantem_cep_igual_e_nao_altera_em_falha_viacep(ambiente):
    cliente, viacep, _ = ambiente
    criado = cliente.post("/parceiros", json=payload_parceiro()).json()
    pid = criado["id"]
    viacep.chamadas = 0

    r_mesmo_cep = cliente.put(
        f"/parceiros/{pid}",
        json={
            "nome": "Associacao Atualizada",
            "email": "contato@bairrovivo.test",
            "cep": "01001000",
            "complemento": None,
        },
    )
    assert r_mesmo_cep.status_code == 200
    assert r_mesmo_cep.json()["nome"] == "Associacao Atualizada"
    assert r_mesmo_cep.json()["complemento"] is None
    assert viacep.chamadas == 0

    viacep.programar(500, {"erro": "falha"})
    viacep.programar(500, {"erro": "falha"})
    r_falha = cliente.put(
        f"/parceiros/{pid}",
        json={
            "nome": "Nome Que Nao Deve Salvar",
            "email": "outro@bairrovivo.test",
            "cep": "20040002",
            "complemento": "Bloco B",
        },
    )
    assert r_falha.status_code == 503
    salvo = cliente.get(f"/parceiros/{pid}").json()
    assert salvo["nome"] == "Associacao Atualizada"
    assert salvo["email"] == "contato@bairrovivo.test"
    assert salvo["cep"] == "01001000"
    assert salvo["cidade"] == "Sao Paulo"


def test_ct11_filtros_paginacao_e_validacao_estrita_put_patch(ambiente):
    cliente, _, _ = ambiente
    cliente.post("/parceiros", json=payload_parceiro(nome="Horta Comunitaria Sul", email="h1@t.test"))
    p2 = cliente.post("/parceiros", json=payload_parceiro(nome="Oficina Musical", email="o2@t.test")).json()
    cliente.patch(f"/parceiros/{p2['id']}", json={"ativo": False})

    busca = cliente.get("/parceiros?nome=horta&ativo=true").json()
    assert busca["paginacao"]["total"] == 1
    assert busca["dados"][0]["nome"] == "Horta Comunitaria Sul"

    alem = cliente.get("/parceiros?pagina=4&tamanho=2").json()
    assert alem["dados"] == []
    assert alem["paginacao"]["total"] == 2
    assert alem["paginacao"]["total_paginas"] == 1

    put_sem_comp = cliente.put(
        "/parceiros/1",
        json={"nome": "Horta Nova", "email": "h1@t.test", "cep": "01001000"},
    )
    assert put_sem_comp.status_code == 422
    assert put_sem_comp.json()["code"] == "validacao_falhou"
    assert isinstance(put_sem_comp.json().get("errors"), list)

    patch_extra = cliente.patch("/parceiros/1", json={"ativo": True, "nome": "Indevido"})
    assert patch_extra.status_code == 422
    assert patch_extra.json()["code"] == "validacao_falhou"

    patch_tipo = cliente.patch("/parceiros/1", json={"ativo": "sim"})
    assert patch_tipo.status_code == 422


def test_ct12_regras_exclusao_e_desativacao_com_projetos(ambiente):
    cliente, _, caminho_db = ambiente
    p_livre = cliente.post("/parceiros", json=payload_parceiro(email="livre@t.test")).json()
    p_proj = cliente.post("/parceiros", json=payload_parceiro(email="comproj@t.test")).json()

    del_ok = cliente.delete(f"/parceiros/{p_livre['id']}")
    assert del_ok.status_code == 204
    assert cliente.get(f"/parceiros/{p_livre['id']}").status_code == 404

    inicializar_banco(caminho_db)
    with transacao_escrita() as conn:
        conn.execute(
            """
            INSERT INTO projetos (parceiro_id, titulo, descricao, horas_previstas_centesimos, status, criado_em, atualizado_em)
            VALUES (?, 'Projeto Teste', 'Descricao valida do projeto', 200, 'rascunho', '2026-11-30T20:00:00+00:00', '2026-11-30T20:00:00+00:00')
            """,
            (p_proj["id"],),
        )

    del_bloq = cliente.delete(f"/parceiros/{p_proj['id']}")
    assert del_bloq.status_code == 409
    assert del_bloq.json()["code"] == "parceiro_com_projetos"

    desativar_rascunho = cliente.patch(f"/parceiros/{p_proj['id']}", json={"ativo": False})
    assert desativar_rascunho.status_code == 200
    assert desativar_rascunho.json()["ativo"] is False

    cliente.patch(f"/parceiros/{p_proj['id']}", json={"ativo": True})
    with transacao_escrita() as conn:
        conn.execute("UPDATE projetos SET status = 'ativo' WHERE parceiro_id = ?", (p_proj["id"],))

    desativar_ativo = cliente.patch(f"/parceiros/{p_proj['id']}", json={"ativo": False})
    assert desativar_ativo.status_code == 409
    assert desativar_ativo.json()["code"] == "parceiro_com_projetos_ativos"


def test_ct13_persistencia_apos_reinicio_no_mesmo_banco(tmp_path, monkeypatch):
    caminho_db = str(tmp_path / "persistencia.db")
    viacep = ServidorViaCepSimulado()
    monkeypatch.setenv("DATABASE_PATH", caminho_db)
    monkeypatch.setenv("VIACEP_BASE_URL", viacep.url_base)

    with TestClient(app) as cliente_1:
        criado = cliente_1.post("/parceiros", json=payload_parceiro()).json()

    with TestClient(app) as cliente_2:
        recuperado = cliente_2.get(f"/parceiros/{criado['id']}")
        assert recuperado.status_code == 200
        assert recuperado.json()["email"] == "contato@bairrovivo.test"

    viacep.fechar()