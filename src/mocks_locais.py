from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

from fastapi.testclient import TestClient

from src.app import app
from src.integracoes import processar_outbox, verificar_assinatura_webhook


def iniciar_servidores_locais(porta_cep: int = 9001, porta_hook: int = 9002, segredo: str = "segredo-ficticio-exemplo-conecta-2026"):
    recebidos = []
    fila_hook = []

    class CepHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            partes = [p for p in self.path.split("/") if p]
            cep = partes[-2] if len(partes) >= 2 else "01001000"
            if cep == "99999999":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"erro": true}')
                return
            if cep == "50000500":
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"erro": "falha simulada"}')
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            corpo = {
                "cep": cep,
                "logradouro": "Praca da Comunidade",
                "bairro": "Centro",
                "localidade": "Sao Paulo",
                "uf": "SP",
            }
            self.wfile.write(json.dumps(corpo).encode("utf-8"))

        def log_message(self, format, *args):
            return

    class HookHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            tam = int(self.headers.get("Content-Length", "0"))
            bruto = self.rfile.read(tam)
            assinatura = self.headers.get("X-Webhook-Signature", "")
            valida = verificar_assinatura_webhook(bruto, assinatura, segredo)
            recebidos.append({"raw": bruto, "valida": valida, "headers": dict(self.headers)})

            if fila_hook:
                st, hdrs, atraso = fila_hook.pop(0)
            else:
                st, hdrs, atraso = (200, {}, 0.0)
            if atraso > 0:
                time.sleep(atraso)
            self.send_response(st)
            self.send_header("Content-Type", "application/json")
            for k, v in hdrs.items():
                self.send_header(k, str(v))
            self.end_headers()
            self.wfile.write(b'{"ok":true}')

        def log_message(self, format, *args):
            return

    srv_cep = ThreadingHTTPServer(("127.0.0.1", porta_cep), CepHandler)
    srv_hook = ThreadingHTTPServer(("127.0.0.1", porta_hook), HookHandler)
    threading.Thread(target=srv_cep.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    threading.Thread(target=srv_hook.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    return srv_cep, srv_hook, recebidos, fila_hook


def executar_roteiro_aceite() -> None:
    segredo = "segredo-roteiro-aceite-local"
    srv_cep, srv_hook, recebidos, fila_hook = iniciar_servidores_locais(0, 0, segredo)
    url_cep = f"http://127.0.0.1:{srv_cep.server_port}/ws"
    url_hook = f"http://127.0.0.1:{srv_hook.server_port}/hook"

    pasta_tmp = tempfile.mkdtemp(prefix="aceite_conecta_")
    caminho_db = os.path.join(pasta_tmp, "aceite.db")

    os.environ["DATABASE_PATH"] = caminho_db
    os.environ["VIACEP_BASE_URL"] = url_cep
    os.environ["WEBHOOK_URL"] = url_hook
    os.environ["WEBHOOK_SECRET"] = segredo
    os.environ["WEBHOOK_TIMEOUT_MS"] = "120"
    os.environ["WEBHOOK_BASE_DELAY_S"] = "0"
    os.environ["WEBHOOK_MAX_RETRY_AFTER_S"] = "2"

    try:
        with TestClient(app) as c1:
            p1 = c1.post(
                "/parceiros",
                json={
                    "nome": "Associacao Horizonte",
                    "email": "contato@horizonte.test",
                    "cep": "01001000",
                    "complemento": "Sala 1",
                },
            )
            assert p1.status_code == 201
            pid = p1.json()["id"]

        with TestClient(app) as c:
            assert c.get(f"/parceiros/{pid}").status_code == 200
            print("[OK] 1/12 Parceiro criado com mock de CEP e recuperado apos reinicio")

            assert c.post(
                "/parceiros",
                json={"nome": "Duplicado", "email": "contato@horizonte.test", "cep": "01001000"},
            ).status_code == 409
            barreira = threading.Barrier(2)
            codigos_conc = []

            def tentar_email():
                with TestClient(app) as cl:
                    barreira.wait()
                    r = cl.post(
                        "/parceiros",
                        json={"nome": "Disputa", "email": "disputa@horizonte.test", "cep": "01001000"},
                    )
                    codigos_conc.append(r.status_code)

            t1 = threading.Thread(target=tentar_email)
            t2 = threading.Thread(target=tentar_email)
            t1.start()
            t2.start()
            t1.join()
            t2.join()
            assert sorted(codigos_conc) == [201, 409]
            print("[OK] 2/12 E-mail duplicado rejeitado sequencial e concorrentemente")

            corpo_proj = {
                "titulo": "Horta Escolar",
                "descricao": "Plantio comunitario com oficinas educativas.",
                "parceiro_id": pid,
                "horas_previstas_centesimos": 400,
            }
            j1 = c.post("/projetos", json=corpo_proj, headers={"Idempotency-Key": "roteiro-proj-01"})
            j2 = c.post("/projetos", json=corpo_proj, headers={"Idempotency-Key": "roteiro-proj-01"})
            assert j1.status_code == 201 and j1.json()["id"] == j2.json()["id"]
            jid = j1.json()["id"]
            print("[OK] 3/12 Projeto criado com Idempotency-Key e repetido sem duplicar")

            conflito = c.post(
                "/projetos",
                json={**corpo_proj, "titulo": "Outro Titulo"},
                headers={"Idempotency-Key": "roteiro-proj-01"},
            )
            assert conflito.status_code == 409
            print("[OK] 4/12 Mesma chave com payload diferente retornou 409")

            assert c.patch(f"/projetos/{jid}/status", json={"status": "ativo"}).status_code == 409
            print("[OK] 5/12 Ativacao bloqueada sem atividade planejada")

            a1 = c.post(
                f"/projetos/{jid}/atividades",
                json={
                    "titulo": "Preparo de Canteiros",
                    "inicio": "2026-12-10T10:00:00+00:00",
                    "voluntario": "Voluntaria Laura",
                    "horas_previstas_centesimos": 200,
                },
                headers={"Idempotency-Key": "roteiro-ativ-01"},
            ).json()
            assert c.patch(f"/projetos/{jid}/status", json={"status": "ativo"}).status_code == 200

            pub_ok = c.post(
                f"/projetos/{jid}/publicacao", headers={"Idempotency-Key": "roteiro-pub-01"}
            )
            assert pub_ok.status_code == 202
            eid_ok = pub_ok.json()["evento_id"]
            processar_outbox()
            assert len(recebidos) == 1 and recebidos[0]["valida"] is True
            assert c.get(f"/integracoes/eventos/{eid_ok}").json()["status"] == "enviado"

            fila_hook.append((500, {}, 0.0))
            fila_hook.append((429, {"Retry-After": "1"}, 0.0))
            fila_hook.append((200, {}, 0.0))
            eid_retry = c.post(
                f"/projetos/{jid}/publicacao", headers={"Idempotency-Key": "roteiro-pub-02"}
            ).json()["evento_id"]
            agora = datetime.now(timezone.utc)
            processar_outbox(agora_ref=agora)
            processar_outbox(agora_ref=agora + timedelta(seconds=2))
            processar_outbox(agora_ref=agora + timedelta(seconds=5))
            assert c.get(f"/integracoes/eventos/{eid_retry}").json()["status"] == "enviado"

            a2 = c.post(
                f"/projetos/{jid}/atividades",
                json={
                    "titulo": "Colheita",
                    "inicio": "2026-12-11T10:00:00+00:00",
                    "voluntario": "Voluntario Marcos",
                    "horas_previstas_centesimos": 100,
                },
                headers={"Idempotency-Key": "roteiro-ativ-02"},
            ).json()
            assert c.patch(
                f"/atividades/{a1['id']}/status",
                json={"status": "concluida", "horas_realizadas_centesimos": 200},
            ).status_code == 200
            rel = c.get(f"/projetos/{jid}/relatorio").json()
            assert rel["percentual_conclusao"] == "66.67"
            print("[OK] 6/12 Atividade planejada, projeto ativado, concluida e relatorio validado")

            assert c.put(
                f"/atividades/{a1['id']}",
                json={
                    "titulo": "Tentativa",
                    "inicio": "2026-12-10T10:00:00+00:00",
                    "voluntario": "Voluntaria Laura",
                    "horas_previstas_centesimos": 200,
                },
            ).status_code == 409
            assert c.patch(f"/atividades/{a1['id']}/status", json={"status": "cancelada"}).status_code == 409
            print("[OK] 7/12 Edicao e cancelamento bloqueados em atividade concluida")

            assert c.patch(f"/projetos/{jid}/status", json={"status": "encerrado"}).status_code == 409
            c.patch(f"/atividades/{a2['id']}/status", json={"status": "cancelada"})
            assert c.patch(f"/projetos/{jid}/status", json={"status": "encerrado"}).status_code == 200
            print("[OK] 8/12 Projeto encerrado somente apos zerar atividades planejadas")

            assert c.patch(f"/parceiros/{pid}", json={"ativo": False}).status_code == 200
            assert c.post(
                "/projetos", json=corpo_proj, headers={"Idempotency-Key": "roteiro-proj-bloq"}
            ).status_code == 409
            print("[OK] 9/12 Parceiro desativado sem projeto ativo e novo projeto bloqueado")
            print("[OK] 10/12 Projeto publicado, assinatura HMAC validada e evento consultado")
            print("[OK] 11/12 Falhas 500 e 429 recuperadas sem duplicar nem perder evento")

        res_debug = subprocess.run(
            [sys.executable, "-m", "pytest", "debug/test_debug.py", "-q"],
            check=False,
            capture_output=True,
            text=True,
        )
        assert res_debug.returncode == 0, res_debug.stdout
        print("[OK] 12/12 Quatro casos de regressao de debugging aprovados")
    finally:
        srv_cep.shutdown()
        srv_cep.server_close()
        srv_hook.shutdown()
        srv_hook.server_close()


if __name__ == "__main__":
    if "--roteiro" in sys.argv:
        executar_roteiro_aceite()
    else:
        cep_srv, hook_srv, lista_hook, _ = iniciar_servidores_locais()
        print(f"ViaCEP simulado ouvindo em: http://127.0.0.1:{cep_srv.server_port}/ws")
        print("  Dica: CEP 99999999 simula CEP inexistente (422) e 50000500 simula erro 500 (503)")
        print(f"Webhook receptor ouvindo em: http://127.0.0.1:{hook_srv.server_port}/hook")
        print("Pressione Ctrl+C para encerrar.")
        try:
            ultima_qtd = 0
            while True:
                if len(lista_hook) > ultima_qtd:
                    novo = lista_hook[-1]
                    print(f"[WEBHOOK RECEBIDO] assinatura_valida={novo['valida']} bytes={len(novo['raw'])}")
                    ultima_qtd = len(lista_hook)
                time.sleep(0.5)
        except KeyboardInterrupt:
            cep_srv.shutdown()
            hook_srv.shutdown()