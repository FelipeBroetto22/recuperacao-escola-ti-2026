from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading

from fastapi.testclient import TestClient
import pytest

from src.app import app


class ServidorCepLocal:
    def __init__(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                corpo = {
                    "cep": "01001-000",
                    "logradouro": "Avenida Comunitaria",
                    "bairro": "Centro",
                    "localidade": "Sao Paulo",
                    "uf": "SP",
                }
                self.wfile.write(json.dumps(corpo).encode("utf-8"))

            def log_message(self, format, *args):
                return

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url_base = f"http://127.0.0.1:{self._httpd.server_port}/ws"
        self._thread = threading.Thread(
            target=self._httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
        )
        self._thread.start()

    def fechar(self):
        self._httpd.shutdown()
        self._httpd.server_close()


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    caminho_db = str(tmp_path / "teste_atividades.db")
    viacep = ServidorCepLocal()
    monkeypatch.setenv("DATABASE_PATH", caminho_db)
    monkeypatch.setenv("VIACEP_BASE_URL", viacep.url_base)
    with TestClient(app) as cliente:
        parceiro = cliente.post(
            "/parceiros",
            json={
                "nome": "Centro Comunitario Esperanca",
                "email": "esperanca@centro.test",
                "cep": "01001000",
                "complemento": None,
            },
        ).json()
        projeto = cliente.post(
            "/projetos",
            json={
                "titulo": "Oficina de Informatica Basica",
                "descricao": "Aulas praticas de computacao para jovens e adultos.",
                "parceiro_id": parceiro["id"],
                "horas_previstas_centesimos": 2000,
            },
            headers={"Idempotency-Key": "chave-proj-base-01"},
        ).json()
        yield cliente, parceiro, projeto
    viacep.fechar()


def payload_atividade(**extras):
    dados = {
        "titulo": "Turma Sabado Manha",
        "inicio": "2026-12-05T09:00:00-03:00",
        "voluntario": "Voluntaria Helena",
        "horas_previstas_centesimos": 200,
    }
    dados.update(extras)
    return dados


def test_ct17_mesma_idempotency_key_em_projetos_e_atividades(ambiente):
    cliente, parceiro, _ = ambiente
    chave_comum = "chave-reutilizada-entre-rotas"

    r_proj = cliente.post(
        "/projetos",
        json={
            "titulo": "Mutirao de Leitura",
            "descricao": "Rodas de leitura na biblioteca comunitaria.",
            "parceiro_id": parceiro["id"],
            "horas_previstas_centesimos": 800,
        },
        headers={"Idempotency-Key": chave_comum},
    )
    assert r_proj.status_code == 201
    jid = r_proj.json()["id"]

    r_ativ = cliente.post(
        f"/projetos/{jid}/atividades",
        json=payload_atividade(),
        headers={"Idempotency-Key": chave_comum},
    )
    assert r_ativ.status_code == 201
    assert r_ativ.json()["projeto_id"] == jid
    assert r_ativ.json()["status"] == "planejada"
    assert r_ativ.json()["horas_realizadas_centesimos"] is None

    replay = cliente.post(
        f"/projetos/{jid}/atividades",
        json=payload_atividade(),
        headers={"Idempotency-Key": chave_comum},
    )
    assert replay.status_code == 201
    assert replay.json()["id"] == r_ativ.json()["id"]


@pytest.mark.parametrize("horas_invalidas", [0, 24, 30, 110, 825, -25])
def test_ct22_limites_invalidos_horas_atividade_retornam_422(ambiente, horas_invalidas):
    cliente, _, projeto = ambiente
    resp = cliente.post(
        f"/projetos/{projeto['id']}/atividades",
        json=payload_atividade(horas_previstas_centesimos=horas_invalidas),
        headers={"Idempotency-Key": f"chave-invalida-{horas_invalidas}"},
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "validacao_falhou"


def test_ct22_limites_validos_minimo_25_e_maximo_800_variante(ambiente):
    cliente, _, projeto = ambiente
    r_min = cliente.post(
        f"/projetos/{projeto['id']}/atividades",
        json=payload_atividade(horas_previstas_centesimos=25),
        headers={"Idempotency-Key": "chave-limite-min-25"},
    )
    assert r_min.status_code == 201

    r_max = cliente.post(
        f"/projetos/{projeto['id']}/atividades",
        json=payload_atividade(horas_previstas_centesimos=800),
        headers={"Idempotency-Key": "chave-limite-max-800"},
    )
    assert r_max.status_code == 201

    sem_offset = cliente.post(
        f"/projetos/{projeto['id']}/atividades",
        json=payload_atividade(inicio="2026-12-05T09:00:00"),
        headers={"Idempotency-Key": "chave-sem-offset-01"},
    )
    assert sem_offset.status_code == 422
    assert sem_offset.json()["code"] == "validacao_falhou"


def test_ct23_fluxo_completo_e_bloqueio_em_projeto_encerrado(ambiente):
    cliente, _, projeto = ambiente
    jid = projeto["id"]

    ativ = cliente.post(
        f"/projetos/{jid}/atividades",
        json=payload_atividade(horas_previstas_centesimos=150),
        headers={"Idempotency-Key": "chave-fluxo-01"},
    ).json()

    assert cliente.patch(f"/projetos/{jid}/status", json={"status": "ativo"}).status_code == 200

    ativ_em_ativo = cliente.post(
        f"/projetos/{jid}/atividades",
        json=payload_atividade(titulo="Atividade Extra", horas_previstas_centesimos=100),
        headers={"Idempotency-Key": "chave-fluxo-02"},
    )
    assert ativ_em_ativo.status_code == 201
    aid_2 = ativ_em_ativo.json()["id"]

    cliente.patch(
        f"/atividades/{ativ['id']}/status",
        json={"status": "concluida", "horas_realizadas_centesimos": 150},
    )
    cliente.patch(f"/atividades/{aid_2}/status", json={"status": "cancelada"})

    assert cliente.patch(f"/projetos/{jid}/status", json={"status": "encerrado"}).status_code == 200

    bloqueada = cliente.post(
        f"/projetos/{jid}/atividades",
        json=payload_atividade(titulo="Tentativa Pos Fechamento"),
        headers={"Idempotency-Key": "chave-fluxo-03"},
    )
    assert bloqueada.status_code == 409
    assert bloqueada.json()["code"] == "projeto_nao_editavel"


def test_ct24_listagem_atividades_filtros_periodo_inclusivo_e_ordenacao(ambiente):
    cliente, _, projeto = ambiente
    jid = projeto["id"]

    a_tarde = cliente.post(
        f"/projetos/{jid}/atividades",
        json=payload_atividade(titulo="Tarde", inicio="2026-12-10T15:00:00+00:00"),
        headers={"Idempotency-Key": "chave-ord-01"},
    ).json()
    a_manha_1 = cliente.post(
        f"/projetos/{jid}/atividades",
        json=payload_atividade(titulo="Manha 1", inicio="2026-12-10T09:00:00-03:00"),
        headers={"Idempotency-Key": "chave-ord-02"},
    ).json()
    a_manha_2 = cliente.post(
        f"/projetos/{jid}/atividades",
        json=payload_atividade(titulo="Manha 2", inicio="2026-12-10T12:00:00Z"),
        headers={"Idempotency-Key": "chave-ord-03"},
    ).json()

    todas = cliente.get(f"/atividades?projeto_id={jid}").json()["dados"]
    assert [x["id"] for x in todas] == [a_manha_1["id"], a_manha_2["id"], a_tarde["id"]]

    recorte = cliente.get(
        "/atividades?de=2026-12-10T12:00:00Z&ate=2026-12-10T12:00:00+00:00&status=planejada"
    ).json()
    assert recorte["paginacao"]["total"] == 2
    assert [x["id"] for x in recorte["dados"]] == [a_manha_1["id"], a_manha_2["id"]]

    data_invalida = cliente.get("/atividades?de=nao-eh-data")
    assert data_invalida.status_code == 400
    assert data_invalida.json()["code"] == "parametro_invalido"


def test_ct25_put_delete_status_imutavel_e_concorrencia_finalizacao(ambiente):
    cliente, _, projeto = ambiente
    jid = projeto["id"]

    a1 = cliente.post(
        f"/projetos/{jid}/atividades",
        json=payload_atividade(),
        headers={"Idempotency-Key": "chave-a1-01"},
    ).json()
    aid = a1["id"]

    editada = cliente.put(
        f"/atividades/{aid}",
        json=payload_atividade(titulo="Turma Editada", horas_previstas_centesimos=250),
    )
    assert editada.status_code == 200
    assert editada.json()["titulo"] == "Turma Editada"

    sem_horas = cliente.patch(f"/atividades/{aid}/status", json={"status": "concluida"})
    assert sem_horas.status_code == 422
    assert sem_horas.json()["code"] == "validacao_falhou"

    cancel_com_horas = cliente.patch(
        f"/atividades/{aid}/status",
        json={"status": "cancelada", "horas_realizadas_centesimos": 100},
    )
    assert cancel_com_horas.status_code == 422
    assert cancel_com_horas.json()["code"] == "validacao_falhou"

    barreira = threading.Barrier(2)
    respostas = []

    def finalizar(corpo):
        with TestClient(app) as c_local:
            barreira.wait()
            respostas.append(c_local.patch(f"/atividades/{aid}/status", json=corpo))

    t1 = threading.Thread(
        target=finalizar,
        args=({"status": "concluida", "horas_realizadas_centesimos": 225},),
    )
    t2 = threading.Thread(target=finalizar, args=({"status": "cancelada"},))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert sorted(r.status_code for r in respostas) == [200, 409]
    erro = [r.json() for r in respostas if r.status_code == 409][0]
    assert erro["code"] == "atividade_finalizada"

    assert cliente.put(f"/atividades/{aid}", json=payload_atividade()).status_code == 409
    assert cliente.delete(f"/atividades/{aid}").status_code == 409

    a_del = cliente.post(
        f"/projetos/{jid}/atividades",
        json=payload_atividade(titulo="Para Apagar"),
        headers={"Idempotency-Key": "chave-apagar-01"},
    ).json()
    assert cliente.delete(f"/atividades/{a_del['id']}").status_code == 204
    assert cliente.get(f"/atividades/{a_del['id']}").status_code == 404


def test_ct26_relatorio_ignora_canceladas_e_arredonda_half_up(ambiente):
    cliente, _, projeto = ambiente
    jid = projeto["id"]

    vazio = cliente.get(f"/projetos/{jid}/relatorio")
    assert vazio.status_code == 200
    assert vazio.json() == {
        "projeto_id": jid,
        "status": "rascunho",
        "atividades_planejadas": 0,
        "atividades_concluidas": 0,
        "atividades_canceladas": 0,
        "horas_previstas_centesimos": 0,
        "horas_realizadas_centesimos": 0,
        "percentual_conclusao": "0.00",
    }

    a_plan = cliente.post(
        f"/projetos/{jid}/atividades",
        json=payload_atividade(titulo="Planejada", horas_previstas_centesimos=200),
        headers={"Idempotency-Key": "chave-rel-01"},
    ).json()
    a_conc_1 = cliente.post(
        f"/projetos/{jid}/atividades",
        json=payload_atividade(titulo="Concluida 1", horas_previstas_centesimos=200),
        headers={"Idempotency-Key": "chave-rel-02"},
    ).json()
    a_conc_2 = cliente.post(
        f"/projetos/{jid}/atividades",
        json=payload_atividade(titulo="Concluida 2", horas_previstas_centesimos=400),
        headers={"Idempotency-Key": "chave-rel-03"},
    ).json()
    a_canc = cliente.post(
        f"/projetos/{jid}/atividades",
        json=payload_atividade(titulo="Cancelada", horas_previstas_centesimos=500),
        headers={"Idempotency-Key": "chave-rel-04"},
    ).json()

    cliente.patch(
        f"/atividades/{a_conc_1['id']}/status",
        json={"status": "concluida", "horas_realizadas_centesimos": 25},
    )
    cliente.patch(f"/atividades/{a_canc['id']}/status", json={"status": "cancelada"})

    rel_meio = cliente.get(f"/projetos/{jid}/relatorio").json()
    assert rel_meio == {
        "projeto_id": jid,
        "status": "rascunho",
        "atividades_planejadas": 2,
        "atividades_concluidas": 1,
        "atividades_canceladas": 1,
        "horas_previstas_centesimos": 800,
        "horas_realizadas_centesimos": 25,
        "percentual_conclusao": "3.13",
    }

    assert a_plan["id"] != a_conc_2["id"]
    assert cliente.get("/projetos/999/relatorio").status_code == 404