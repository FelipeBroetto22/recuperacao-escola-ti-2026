"""Cria dados de exemplo SOMENTE pela API HTTP e imprime o id do projeto.

Uso: docker compose run --rm testes python scripts/popular.py
Em um volume vazio o projeto criado tem id 1. Progresso vai para stderr;
stdout recebe apenas o id.
"""

import os
import sys
import uuid

import httpx


def exigir(resposta: httpx.Response, status: int) -> dict:
    if resposta.status_code != status:
        raise SystemExit(
            f"{resposta.request.method} {resposta.request.url.path}: "
            f"esperado {status}, veio {resposta.status_code}: {resposta.text}"
        )
    return resposta.json()


def popular(cliente: httpx.Client) -> int:
    marca = uuid.uuid4().hex[:8]
    parceiro = exigir(
        cliente.post(
            "/parceiros",
            json={"nome": "Associacao Horizonte", "email": f"contato-{marca}@horizonte.test", "cep": "01001000"},
        ),
        201,
    )
    projeto = exigir(
        cliente.post(
            "/projetos",
            json={
                "titulo": "Horta Comunitaria",
                "descricao": "Plantio comunitario com oficinas educativas para as familias do bairro.",
                "parceiro_id": parceiro["id"],
                "horas_previstas_centesimos": 1600,
            },
            headers={"Idempotency-Key": f"popular-proj-{marca}"},
        ),
        201,
    )
    pid = projeto["id"]

    # (titulo, voluntario, horas previstas, status final, horas realizadas)
    atividades = [
        ("Preparo dos canteiros", "Ana Souza", 400, "concluida", 400),
        ("Plantio das mudas", "Bruno Lima", 300, "concluida", 350),
        ("Oficina de compostagem", "Carla Dias", 200, "concluida", 200),
        ("Compra de ferramentas", "Diego Alves", 100, "cancelada", None),
        ("Colheita coletiva", "Ana Souza", 400, "planejada", None),
        ("Feira de trocas", "Elisa Rocha", 200, "planejada", None),
    ]
    criadas = []
    for dia, (titulo, voluntario, previstas, status, realizadas) in enumerate(atividades, start=1):
        criada = exigir(
            cliente.post(
                f"/projetos/{pid}/atividades",
                json={
                    "titulo": titulo,
                    "inicio": f"2026-12-{dia + 13:02d}T09:00:00-03:00",
                    "voluntario": voluntario,
                    "horas_previstas_centesimos": previstas,
                },
                headers={"Idempotency-Key": f"popular-ativ-{marca}-{dia}"},
            ),
            201,
        )
        criadas.append((criada["id"], status, realizadas))

    # ativar exige ao menos uma atividade planejada
    exigir(cliente.patch(f"/projetos/{pid}/status", json={"status": "ativo"}), 200)

    for atividade_id, status, realizadas in criadas:
        if status == "planejada":
            continue
        corpo = {"status": status}
        if realizadas is not None:
            corpo["horas_realizadas_centesimos"] = realizadas
        exigir(cliente.patch(f"/atividades/{atividade_id}/status", json=corpo), 200)

    print(f"parceiro={parceiro['id']} projeto={pid} atividades={len(criadas)}", file=sys.stderr)
    return pid


def main() -> None:
    base = os.environ.get("API_BASE_URL", "http://127.0.0.1:8137")
    with httpx.Client(base_url=base, timeout=10.0) as cliente:
        print(popular(cliente))


if __name__ == "__main__":
    main()
