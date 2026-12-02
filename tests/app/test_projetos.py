from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading

from fastapi.testclient import TestClient
import pytest

from src.app import app
from src.banco import transacao_escrita


class ServidorCepLocal:
    def __init__(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                corpo = {
                    "cep": "01001-000",
                    "logradouro": "Rua das Oficinas",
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
    caminho_db = str(tmp_path / "teste_projetos.db")
    viacep = ServidorCepLocal()
    monkeypatch.setenv("DATABASE_PATH", caminho_db)
    monkeypatch.setenv("VIACEP_BASE_URL", viacep.url_base)
    with TestClient(app) as cliente:
        parceiro = cliente.post(
            "/parceiros",
            json={
                "nome": "Instituto Sementes",
                "email": "contato@sementes.test",
                "cep": "01001000",
                "complemento": None,
            },
        ).json()
        yield cliente, parceiro
    viacep.fechar()


def payload_projeto(parceiro_id=1, **extras):
    dados = {
        "titulo": "Reforco Escolar Comunitario",
        "descricao": "Aulas semanais de apoio em matematica e leitura.",
        "parceiro_id": parceiro_id,
        "horas_previstas_centesimos": 1200,
    }
    dados.update(extras)
    return dados


def test_ct14_criar_projeto_parceiro_inexistente_ou_inativo(ambiente):
    cliente, parceiro = ambiente

    r_ausente = cliente.post(
        "/projetos",
        json=payload_projeto(parceiro_id=999),
        headers={"Idempotency-Key": "chave-parceiro-999"},
    )
    assert r_ausente.status_code == 404
    assert r_ausente.json()["code"] == "parceiro_nao_encontrado"

    cliente.patch(f"/parceiros/{parceiro['id']}", json={"ativo": False})
    r_inativo = cliente.post(
        "/projetos",
        json=payload_projeto(parceiro_id=parceiro["id"]),
        headers={"Idempotency-Key": "chave-parceiro-inativo"},
    )
    assert r_inativo.status_code == 409
    assert r_inativo.json()["code"] == "parceiro_inativo"


def test_ct15_idempotency_key_validacao_replay_e_conflito(ambiente):
    cliente, parceiro = ambiente

    sem_chave = cliente.post("/projetos", json=payload_projeto(parceiro["id"]))
    assert sem_chave.status_code == 422
    assert sem_chave.json()["code"] == "idempotency_key_invalida"

    chave_curta = cliente.post(
        "/projetos",
        json=payload_projeto(parceiro["id"]),
        headers={"Idempotency-Key": "1234567"},
    )
    assert chave_curta.status_code == 422
    assert chave_curta.json()["code"] == "idempotency_key_invalida"

    corpo_1 = payload_projeto(parceiro["id"])
    r1 = cliente.post("/projetos", json=corpo_1, headers={"Idempotency-Key": "chave-projeto-001"})
    assert r1.status_code == 201
    assert r1.json()["status"] == "rascunho"

    corpo_mesmo_reordenado = {
        "horas_previstas_centesimos": 1200,
        "parceiro_id": parceiro["id"],
        "descricao": "Aulas semanais de apoio em matematica e leitura.",
        "titulo": "Reforco Escolar Comunitario",
    }
    r2 = cliente.post(
        "/projetos",
        json=corpo_mesmo_reordenado,
        headers={"Idempotency-Key": "chave-projeto-001"},
    )
    assert r2.status_code == 201
    assert r2.json() == r1.json()
    assert cliente.get("/projetos").json()["paginacao"]["total"] == 1

    r_conflito = cliente.post(
        "/projetos",
        json=payload_projeto(parceiro["id"], titulo="Outro Titulo Diferente"),
        headers={"Idempotency-Key": "chave-projeto-001"},
    )
    assert r_conflito.status_code == 409
    assert r_conflito.json()["code"] == "idempotencia_conflito"


def test_ct15_idempotency_key_expirada_permite_nova_execucao(ambiente):
    cliente, parceiro = ambiente
    r1 = cliente.post(
        "/projetos",
        json=payload_projeto(parceiro["id"], titulo="Projeto Antigo"),
        headers={"Idempotency-Key": "chave-expiravel-01"},
    )
    assert r1.status_code == 201

    passado = (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat(timespec="seconds")
    with transacao_escrita() as conn:
        conn.execute(
            "UPDATE idempotencia SET expira_em = ? WHERE chave = ?",
            (passado, "chave-expiravel-01"),
        )

    r2 = cliente.post(
        "/projetos",
        json=payload_projeto(parceiro["id"], titulo="Projeto Novo Apos 24h"),
        headers={"Idempotency-Key": "chave-expiravel-01"},
    )
    assert r2.status_code == 201
    assert r2.json()["id"] != r1.json()["id"]


def test_ct16_concorrencia_mesma_idempotency_key_cria_unico_projeto(ambiente):
    cliente, parceiro = ambiente
    barreira = threading.Barrier(2)
    respostas = []
    corpo = payload_projeto(parceiro["id"], titulo="Projeto Simultaneo")

    def enviar():
        with TestClient(app) as c_local:
            barreira.wait()
            resp = c_local.post(
                "/projetos",
                json=corpo,
                headers={"Idempotency-Key": "chave-simultanea-99"},
            )
            respostas.append(resp)

    t1 = threading.Thread(target=enviar)
    t2 = threading.Thread(target=enviar)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert [r.status_code for r in respostas] == [201, 201]
    assert respostas[0].json()["id"] == respostas[1].json()["id"]
    assert cliente.get("/projetos").json()["paginacao"]["total"] == 1


def test_ct17_escopo_idempotencia_separa_rotas_diferentes(ambiente):
    cliente, parceiro = ambiente
    agora = datetime.now(timezone.utc)
    expira = (agora + timedelta(hours=24)).isoformat(timespec="seconds")
    with transacao_escrita() as conn:
        conn.execute(
            """
            INSERT INTO idempotencia (rota, chave, payload_hash, estado, status_http, corpo_json, criado_em, expira_em)
            VALUES ('POST /outra-rota', 'chave-compartilhada-10', 'hash-diferente', 'concluido', 201, '{"id":99}', ?, ?)
            """,
            (agora.isoformat(timespec="seconds"), expira),
        )

    resp = cliente.post(
        "/projetos",
        json=payload_projeto(parceiro["id"]),
        headers={"Idempotency-Key": "chave-compartilhada-10"},
    )
    assert resp.status_code == 201
    assert resp.json()["id"] == 1


def test_ct18_transicoes_status_e_regras_atividades_parceiro(ambiente):
    cliente, parceiro = ambiente
    proj = cliente.post(
        "/projetos",
        json=payload_projeto(parceiro["id"]),
        headers={"Idempotency-Key": "chave-transicoes-01"},
    ).json()
    jid = proj["id"]

    pular_encerrado = cliente.patch(f"/projetos/{jid}/status", json={"status": "encerrado"})
    assert pular_encerrado.status_code == 409
    assert pular_encerrado.json()["code"] == "transicao_status_invalida"

    sem_ativ = cliente.patch(f"/projetos/{jid}/status", json={"status": "ativo"})
    assert sem_ativ.status_code == 409
    assert sem_ativ.json()["code"] == "projeto_sem_atividade_planejada"

    with transacao_escrita() as conn:
        conn.execute(
            """
            INSERT INTO atividades
                (projeto_id, titulo, inicio, voluntario, horas_previstas_centesimos, status, criado_em, atualizado_em)
            VALUES (?, 'Oficina Inicial', '2026-12-05T14:00:00+00:00', 'Voluntaria Clara', 200, 'planejada', '2026-12-01T10:00:00+00:00', '2026-12-01T10:00:00+00:00')
            """,
            (jid,),
        )

    cliente.patch(f"/parceiros/{parceiro['id']}", json={"ativo": False})
    parceiro_off = cliente.patch(f"/projetos/{jid}/status", json={"status": "ativo"})
    assert parceiro_off.status_code == 409
    assert parceiro_off.json()["code"] == "parceiro_inativo"

    cliente.patch(f"/parceiros/{parceiro['id']}", json={"ativo": True})
    ativado = cliente.patch(f"/projetos/{jid}/status", json={"status": "ativo"})
    assert ativado.status_code == 200
    assert ativado.json()["status"] == "ativo"

    encerrar_com_plan = cliente.patch(f"/projetos/{jid}/status", json={"status": "encerrado"})
    assert encerrar_com_plan.status_code == 409
    assert encerrar_com_plan.json()["code"] == "projeto_com_atividades_planejadas"

    with transacao_escrita() as conn:
        conn.execute(
            "UPDATE atividades SET status = 'concluida', horas_realizadas_centesimos = 200 WHERE projeto_id = ?",
            (jid,),
        )

    encerrado = cliente.patch(f"/projetos/{jid}/status", json={"status": "encerrado"})
    assert encerrado.status_code == 200
    assert encerrado.json()["status"] == "encerrado"

    retrocesso = cliente.patch(f"/projetos/{jid}/status", json={"status": "ativo"})
    assert retrocesso.status_code == 409
    assert retrocesso.json()["code"] == "transicao_status_invalida"


def test_ct19_put_e_delete_projeto_respeitam_estado_e_atividades(ambiente):
    cliente, parceiro = ambiente
    p_limpo = cliente.post(
        "/projetos",
        json=payload_projeto(parceiro["id"], titulo="Rascunho Limpo"),
        headers={"Idempotency-Key": "chave-put-del-01"},
    ).json()

    editado = cliente.put(
        f"/projetos/{p_limpo['id']}",
        json=payload_projeto(parceiro["id"], titulo="Rascunho Editado", horas_previstas_centesimos=1500),
    )
    assert editado.status_code == 200
    assert editado.json()["titulo"] == "Rascunho Editado"
    assert editado.json()["horas_previstas_centesimos"] == 1500

    apagado = cliente.delete(f"/projetos/{p_limpo['id']}")
    assert apagado.status_code == 204
    assert cliente.get(f"/projetos/{p_limpo['id']}").status_code == 404

    p_com_ativ = cliente.post(
        "/projetos",
        json=payload_projeto(parceiro["id"], titulo="Rascunho Com Atividade"),
        headers={"Idempotency-Key": "chave-put-del-02"},
    ).json()
    jid = p_com_ativ["id"]

    with transacao_escrita() as conn:
        conn.execute(
            """
            INSERT INTO atividades
                (projeto_id, titulo, inicio, voluntario, horas_previstas_centesimos, status, criado_em, atualizado_em)
            VALUES (?, 'Visita Tecnica', '2026-12-06T09:00:00+00:00', 'Voluntario Diego', 100, 'planejada', '2026-12-01T10:00:00+00:00', '2026-12-01T10:00:00+00:00')
            """,
            (jid,),
        )

    del_com_ativ = cliente.delete(f"/projetos/{jid}")
    assert del_com_ativ.status_code == 409
    assert del_com_ativ.json()["code"] == "projeto_com_atividades"

    cliente.patch(f"/projetos/{jid}/status", json={"status": "ativo"})
    put_ativo = cliente.put(f"/projetos/{jid}", json=payload_projeto(parceiro["id"]))
    assert put_ativo.status_code == 409
    assert put_ativo.json()["code"] == "projeto_nao_editavel"

    del_ativo = cliente.delete(f"/projetos/{jid}")
    assert del_ativo.status_code == 409
    assert del_ativo.json()["code"] == "projeto_nao_editavel"


def test_ct20_listagem_projetos_paginacao_e_filtros(ambiente):
    cliente, parceiro = ambiente
    p2 = cliente.post(
        "/parceiros",
        json={
            "nome": "Associacao Cultural Leste",
            "email": "leste@cultural.test",
            "cep": "01001000",
            "complemento": None,
        },
    ).json()

    for idx in range(1, 12):
        cliente.post(
            "/projetos",
            json=payload_projeto(parceiro["id"], titulo=f"Projeto Rede {idx:02d}"),
            headers={"Idempotency-Key": f"chave-lista-{idx:02d}"},
        )
    cliente.post(
        "/projetos",
        json=payload_projeto(p2["id"], titulo="Projeto Parceiro Dois"),
        headers={"Idempotency-Key": "chave-lista-p2"},
    )

    pag_padrao = cliente.get("/projetos").json()
    assert len(pag_padrao["dados"]) == 10
    assert pag_padrao["paginacao"] == {
        "pagina": 1,
        "tamanho": 10,
        "total": 12,
        "total_paginas": 2,
    }

    pag_alem = cliente.get("/projetos?pagina=3").json()
    assert pag_alem["dados"] == []
    assert pag_alem["paginacao"]["total"] == 12

    filtrado = cliente.get(f"/projetos?parceiro_id={p2['id']}&status=rascunho").json()
    assert filtrado["paginacao"]["total"] == 1
    assert filtrado["dados"][0]["titulo"] == "Projeto Parceiro Dois"

    status_ruim = cliente.get("/projetos?status=inexistente")
    assert status_ruim.status_code == 400
    assert status_ruim.json()["code"] == "parametro_invalido"


def test_ct21_projeto_inexistente_retorna_404(ambiente):
    cliente, parceiro = ambiente
    assert cliente.get("/projetos/999").status_code == 404
    assert cliente.get("/projetos/999").json()["code"] == "projeto_nao_encontrado"
    assert cliente.put("/projetos/999", json=payload_projeto(parceiro["id"])).status_code == 404
    assert cliente.patch("/projetos/999/status", json={"status": "ativo"}).status_code == 404
    assert cliente.delete("/projetos/999").status_code == 404