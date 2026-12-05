"""GET /projetos/{id}/voluntarios: critérios C1 a C19 de docs/voluntarios/spec.md."""

import itertools
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from src.app import app
from tests.app.test_atividades import ServidorCepLocal

LIMITE = json.loads(
    (Path(__file__).resolve().parents[2] / "variante" / "te.json").read_text(encoding="utf-8")
)["limite_voluntarios"]

NOMES = [
    "Alice Prado", "Breno Dias", "Celia Nunes", "Davi Rocha", "Elisa Moura",
    "Fabio Leal", "Gilda Paz", "Hugo Serra", "Iris Campos", "Jonas Vidal",
]

_sequencia = itertools.count(1)


def chave():
    return f"chave-voluntarios-{next(_sequencia):05d}"


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    viacep = ServidorCepLocal()
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "teste_voluntarios.db"))
    monkeypatch.setenv("VIACEP_BASE_URL", viacep.url_base)
    with TestClient(app) as c:
        yield c
    viacep.fechar()


@pytest.fixture
def parceiro_id(cliente):
    resp = cliente.post(
        "/parceiros",
        json={
            "nome": "Associacao Ficticia Horizonte",
            "email": "horizonte@associacao.test",
            "cep": "01001000",
            "complemento": None,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


@pytest.fixture
def novo_projeto(cliente, parceiro_id):
    def criar():
        resp = cliente.post(
            "/projetos",
            json={
                "titulo": f"Projeto Ficticio {next(_sequencia)}",
                "descricao": "Projeto ficticio para consolidar horas voluntarias.",
                "parceiro_id": parceiro_id,
                "horas_previstas_centesimos": 10000,
            },
            headers={"Idempotency-Key": chave()},
        )
        assert resp.status_code == 201, resp.text
        return resp.json()["id"]

    return criar


@pytest.fixture
def projeto(novo_projeto):
    return novo_projeto()


def dados_atividade(voluntario, previstas=800, inicio="2026-12-05T09:00:00-03:00"):
    return {
        "titulo": "Atividade Ficticia",
        "inicio": inicio,
        "voluntario": voluntario,
        "horas_previstas_centesimos": previstas,
    }


def criar(cliente, projeto_id, voluntario, **extras):
    resp = cliente.post(
        f"/projetos/{projeto_id}/atividades",
        json=dados_atividade(voluntario, **extras),
        headers={"Idempotency-Key": chave()},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def concluir(cliente, atividade_id, horas):
    resp = cliente.patch(
        f"/atividades/{atividade_id}/status",
        json={"status": "concluida", "horas_realizadas_centesimos": horas},
    )
    assert resp.status_code == 200, resp.text


def cancelar(cliente, atividade_id):
    resp = cliente.patch(f"/atividades/{atividade_id}/status", json={"status": "cancelada"})
    assert resp.status_code == 200, resp.text


def feita(cliente, projeto_id, voluntario, horas, **extras):
    atividade_id = criar(cliente, projeto_id, voluntario, **extras)
    concluir(cliente, atividade_id, horas)
    return atividade_id


def item(voluntario, quantidade, horas):
    return {
        "voluntario": voluntario,
        "atividades_concluidas": quantidade,
        "horas_realizadas_centesimos": horas,
    }


def consultar(cliente, projeto_id):
    """Exige 200 e o envelope de C1; devolve a lista de voluntários."""
    resp = cliente.get(f"/projetos/{projeto_id}/voluntarios")
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    assert set(corpo) == {"projeto_id", "voluntarios"}
    assert corpo["projeto_id"] == projeto_id
    return corpo["voluntarios"]


def test_c1_c2_resposta_exata_do_exemplo_da_especificacao(cliente, novo_projeto):
    """C1, C2, C3, C10, C11: envelope, chaves, tipos e ordem."""
    novo_projeto()
    projeto_id = novo_projeto()  # id diferente de 1
    feita(cliente, projeto_id, "Zuleica Reis", 250)
    feita(cliente, projeto_id, "Ângela Souza", 250)
    feita(cliente, projeto_id, "Bruno Lima", 400)
    feita(cliente, projeto_id, "Bruno Lima", 200)

    resp = cliente.get(f"/projetos/{projeto_id}/voluntarios")

    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].split(";")[0] == "application/json"
    assert resp.json() == {
        "projeto_id": projeto_id,
        "voluntarios": [
            item("Bruno Lima", 2, 600),
            item("Ângela Souza", 1, 250),
            item("Zuleica Reis", 1, 250),
        ],
    }
    for voluntario in resp.json()["voluntarios"]:
        assert type(voluntario["atividades_concluidas"]) is int
        assert type(voluntario["horas_realizadas_centesimos"]) is int


def test_c3_soma_horas_realizadas_e_nao_previstas(cliente, projeto):
    """C3: realizadas abaixo e acima das previstas."""
    feita(cliente, projeto, "Alice Prado", 25, previstas=800)
    feita(cliente, projeto, "Alice Prado", 800, previstas=25)
    feita(cliente, projeto, "Alice Prado", 75, previstas=500)

    assert consultar(cliente, projeto) == [item("Alice Prado", 3, 900)]


@pytest.mark.parametrize("status_final", ["ativo", "encerrado"])
def test_c1_c3_status_do_projeto_nao_muda_a_resposta(cliente, projeto, status_final):
    """C1, C3 (decisão D15)."""
    feita(cliente, projeto, "Alice Prado", 150)
    planejada = criar(cliente, projeto, "Breno Dias")  # a ativação exige uma planejada
    resp = cliente.patch(f"/projetos/{projeto}/status", json={"status": "ativo"})
    assert resp.status_code == 200, resp.text
    if status_final == "encerrado":
        cancelar(cliente, planejada)
        resp = cliente.patch(f"/projetos/{projeto}/status", json={"status": "encerrado"})
        assert resp.status_code == 200, resp.text

    assert consultar(cliente, projeto) == [item("Alice Prado", 1, 150)]


def test_c4_planejadas_e_canceladas_nao_contam_nem_aparecem(cliente, projeto):
    """C4."""
    feita(cliente, projeto, "Alice Prado", 100)
    criar(cliente, projeto, "Alice Prado")
    cancelar(cliente, criar(cliente, projeto, "Alice Prado"))
    criar(cliente, projeto, "Breno Dias")
    cancelar(cliente, criar(cliente, projeto, "Celia Nunes"))

    assert consultar(cliente, projeto) == [item("Alice Prado", 1, 100)]


def test_c5_c8_outros_projetos_nao_entram(cliente, novo_projeto):
    """C5 e C8: outro projeto não soma nem define a grafia, mesmo com id menor."""
    outro = novo_projeto()
    alvo = novo_projeto()
    feita(cliente, outro, "ALICE PRADO", 800)
    feita(cliente, outro, "Breno Dias", 700)
    feita(cliente, alvo, "Alice Prado", 100)

    assert consultar(cliente, alvo) == [item("Alice Prado", 1, 100)]
    assert consultar(cliente, outro) == [
        item("ALICE PRADO", 1, 800),
        item("Breno Dias", 1, 700),
    ]


@pytest.mark.parametrize(
    "grafias",
    [
        ["Maria Silva", "MARIA SILVA", "maria silva"],
        ["João Pires", "Joao Pires"],
        ["Joao Pires", "João Pires"],
        ["João Gonçalves", "JOAO GONCALVES", "joão gonçalves"],
        ["Ângela Souza", "angela souza", "ANGELA SOUZA", "ÂNGELA SOUZA"],
        ["Zoë Müller", "ZOE MULLER"],
        ["José Antunes", "José Antunes".upper(), "Jose Antunes"],
    ],
)
def test_c6_caixa_e_acentos_formam_um_unico_item(cliente, projeto, grafias):
    """C6, C8: um item somado, com a primeira grafia."""
    for grafia in grafias:
        feita(cliente, projeto, grafia, 125)

    assert consultar(cliente, projeto) == [
        item(grafias[0], len(grafias), 125 * len(grafias))
    ]


@pytest.mark.parametrize(
    "variante",
    [
        "  Ana   Paula  ",
        "Ana  Paula",
        " Ana Paula",
        "Ana Paula ",
        "Ana\tPaula",
        "Ana\nPaula",
        "Ana Paula",
        " Ana \t\n Paula ",
    ],
)
def test_c7_c9_espacos_em_branco_agrupam(cliente, projeto, variante):
    """C7, C9 (decisões D3, D10, D11): a variante é cadastrada primeiro."""
    feita(cliente, projeto, variante, 100)
    feita(cliente, projeto, "Ana Paula", 200)

    assert consultar(cliente, projeto) == [item("Ana Paula", 2, 300)]


@pytest.mark.parametrize(
    "outro_nome", ["Anapaula", "Ana-Paula", "Ana P.", "Ana Paula Reis", "Ana'Paula"]
)
def test_c7_presenca_de_espaco_e_nomes_parecidos_diferenciam(cliente, projeto, outro_nome):
    """C7 (decisão D12): são dois itens."""
    feita(cliente, projeto, "Ana Paula", 200)
    feita(cliente, projeto, outro_nome, 100)

    assert consultar(cliente, projeto) == [
        item("Ana Paula", 1, 200),
        item(outro_nome, 1, 100),
    ]


@pytest.mark.parametrize(
    "grafias",
    [
        ["Maria Silva", "MARIA SILVA", "maria silva"],
        ["maria silva", "Maria Silva", "MARIA SILVA"],
        ["MARIA SILVA", "maria silva", "Maria Silva"],
    ],
)
def test_c8_grafia_e_a_de_menor_id_nao_a_da_primeira_conclusao(cliente, projeto, grafias):
    """C8 (D7): conclui na ordem inversa, com inicio mais antigo nas atividades posteriores
    e com as grafias posteriores mais frequentes."""
    primeira = criar(cliente, projeto, grafias[0], inicio="2026-12-20T09:00:00-03:00")
    segunda = criar(cliente, projeto, grafias[1], inicio="2026-12-10T09:00:00-03:00")
    terceira = criar(cliente, projeto, grafias[2], inicio="2026-12-01T09:00:00-03:00")
    quarta = criar(cliente, projeto, grafias[2], inicio="2026-11-20T09:00:00-03:00")
    for atividade_id in (quarta, terceira, segunda, primeira):
        concluir(cliente, atividade_id, 100)

    assert consultar(cliente, projeto) == [item(grafias[0], 4, 400)]


def test_c8_planejada_e_cancelada_com_id_menor_nao_definem_a_grafia(cliente, projeto):
    """C8, C4 (D8)."""
    criar(cliente, projeto, "MARIA SILVA")
    cancelar(cliente, criar(cliente, projeto, "maria silva"))
    feita(cliente, projeto, "Maria Silva", 100)
    feita(cliente, projeto, "mARIA sILVA", 100)

    assert consultar(cliente, projeto) == [item("Maria Silva", 2, 200)]


def test_c8_nome_editado_enquanto_planejada_vale_o_atual(cliente, projeto):
    """C8 (D9)."""
    primeira = criar(cliente, projeto, "maria silva")
    feita(cliente, projeto, "Maria Silva", 100)
    resp = cliente.put(f"/atividades/{primeira}", json=dados_atividade("MARIA SILVA"))
    assert resp.status_code == 200, resp.text
    concluir(cliente, primeira, 100)

    assert consultar(cliente, projeto) == [item("MARIA SILVA", 2, 200)]


def test_c9_grafia_preserva_caixa_e_acentos_e_normaliza_espacos(cliente, projeto):
    """C9."""
    feita(cliente, projeto, "  ângela   SOUZA ", 100)
    feita(cliente, projeto, "Angela Souza", 100)

    assert consultar(cliente, projeto) == [item("ângela SOUZA", 2, 200)]


def test_c10_ordena_por_horas_decrescentes(cliente, projeto):
    """C10: contraria quantidade, nome e cadastro; 1000 > 900 também como número."""
    for _ in range(4):
        feita(cliente, projeto, "Alice Prado", 25)
    feita(cliente, projeto, "Breno Dias", 800)
    feita(cliente, projeto, "Breno Dias", 100)
    feita(cliente, projeto, "Celia Nunes", 125)
    for _ in range(2):
        feita(cliente, projeto, "Davi Rocha", 500)

    assert consultar(cliente, projeto) == [
        item("Davi Rocha", 2, 1000),
        item("Breno Dias", 2, 900),
        item("Celia Nunes", 1, 125),
        item("Alice Prado", 4, 100),
    ]


@pytest.mark.parametrize(
    "antes,depois",
    [
        ("Ângela", "Zuleica"),
        ("bruno", "Carla"),
        ("Bruno", "carla"),
        ("Évora", "Fabio"),
        ("Ana Zulu", "ANA   zumbi"),
        ("Ana Bravo", "Anabela"),
        ("Lia   Costa", "Lia Duarte"),
        ("Lia Bravo", "  Lia   Costa  "),
        ("Maria Reis", "  Noel Reis"),
        ("Ana Paula", "Anapaula"),
    ],
)
@pytest.mark.parametrize("invertido", [False, True])
def test_c11_empate_em_ordem_alfabetica_da_chave(cliente, projeto, antes, depois, invertido):
    """C11 (D4): nas duas ordens de cadastro."""
    nomes = [antes, depois]
    for nome in reversed(nomes) if invertido else nomes:
        feita(cliente, projeto, nome, 200)

    exibidos = [v["voluntario"] for v in consultar(cliente, projeto)]

    assert exibidos == [" ".join(antes.split()), " ".join(depois.split())]


def test_c11_empate_nao_e_decidido_pela_quantidade(cliente, projeto):
    """C11."""
    feita(cliente, projeto, "Breno Dias", 100)
    feita(cliente, projeto, "Breno Dias", 100)
    feita(cliente, projeto, "Alice Prado", 200)
    feita(cliente, projeto, "Celia Nunes", 100)
    feita(cliente, projeto, "Celia Nunes", 100)

    assert consultar(cliente, projeto) == [
        item("Alice Prado", 1, 200),
        item("Breno Dias", 2, 200),
        item("Celia Nunes", 2, 200),
    ]


@pytest.mark.parametrize("quantidade", [1, LIMITE - 1, LIMITE, LIMITE + 1, LIMITE + 3])
def test_c12_c13_limite_abaixo_no_valor_e_acima(cliente, projeto, quantidade):
    """C12, C13: o de mais horas é cadastrado por último."""
    for posicao, nome in enumerate(NOMES[:quantidade], start=1):
        feita(cliente, projeto, nome, 25 * posicao)

    esperado = [
        item(nome, 1, 25 * posicao)
        for posicao, nome in reversed(list(enumerate(NOMES[:quantidade], start=1)))
    ][:LIMITE]

    assert consultar(cliente, projeto) == esperado


@pytest.mark.parametrize("invertido", [False, True])
def test_c13_empate_no_ponto_de_corte(cliente, projeto, invertido):
    """C13, C11 (D14): LIMITE-1 acima e dois empatados na última vaga."""
    acima = NOMES[2 : 2 + LIMITE - 1]
    for nome in acima:
        feita(cliente, projeto, nome, 500)
    empatados = ["Ângela Reis", "Zuleica Reis"]
    for nome in reversed(empatados) if invertido else empatados:
        feita(cliente, projeto, nome, 100)

    assert consultar(cliente, projeto) == [item(n, 1, 500) for n in acima] + [
        item("Ângela Reis", 1, 100)
    ]


def test_c13_todos_empatados_ficam_os_primeiros_em_ordem_alfabetica(cliente, projeto):
    """C13, C11."""
    nomes = NOMES[: LIMITE + 2]
    for nome in reversed(nomes):
        feita(cliente, projeto, nome, 100)

    assert consultar(cliente, projeto) == [item(n, 1, 100) for n in nomes[:LIMITE]]


def test_c14_limite_conta_voluntarios_agrupados(cliente, projeto):
    """C14: várias grafias ocupam uma posição; LIMITE voluntários aparecem todos."""
    for grafia in ["Alice Prado", "ALICE PRADO", "alice  prado", " Álice Prado ", "Alice Prádo"]:
        feita(cliente, projeto, grafia, 200)
    demais = NOMES[1:LIMITE]
    for nome in demais:
        feita(cliente, projeto, nome, 300)

    assert consultar(cliente, projeto) == [item("Alice Prado", 5, 1000)] + [
        item(n, 1, 300) for n in demais
    ]


def test_c14_limite_aplicado_depois_da_soma_e_da_ordenacao(cliente, projeto):
    """C14: o primeiro colocado só lidera com a soma e é cadastrado por último."""
    outros = NOMES[: LIMITE + 1]
    for nome in outros:
        feita(cliente, projeto, nome, 300)
    for grafia in ["Zuleica Reis", "ZULEICA REIS", "zuleica reis", "Zuleica  Reis"]:
        feita(cliente, projeto, grafia, 100)

    assert consultar(cliente, projeto) == [item("Zuleica Reis", 4, 400)] + [
        item(n, 1, 300) for n in outros[: LIMITE - 1]
    ]


def test_c15_projeto_sem_atividades_devolve_lista_vazia(cliente, novo_projeto):
    """C15: mesmo havendo dados em outro projeto."""
    feita(cliente, novo_projeto(), "Alice Prado", 100)

    assert consultar(cliente, novo_projeto()) == []


@pytest.mark.parametrize("situacoes", [["planejada"], ["cancelada"], ["planejada", "cancelada"]])
def test_c16_so_planejadas_ou_canceladas_devolve_lista_vazia(cliente, projeto, situacoes):
    """C16, C4."""
    for situacao in situacoes:
        atividade_id = criar(cliente, projeto, "Alice Prado")
        if situacao == "cancelada":
            cancelar(cliente, atividade_id)

    assert consultar(cliente, projeto) == []


def verificar_404(resp):
    assert resp.status_code == 404, resp.text
    assert resp.headers["content-type"].split(";")[0] == "application/problem+json"
    corpo = resp.json()
    campos = {"type", "title", "status", "detail", "instance", "code", "correlation_id"}
    assert campos <= set(corpo)
    assert corpo["status"] == 404
    assert corpo["code"] == "projeto_nao_encontrado"
    assert resp.headers["x-correlation-id"]
    assert resp.headers["x-correlation-id"] == corpo["correlation_id"]


@pytest.mark.parametrize("inexistente", [2, 999999])
def test_c17_c18_projeto_inexistente_devolve_404(cliente, projeto, inexistente):
    """C17, C18."""
    feita(cliente, projeto, "Alice Prado", 100)

    verificar_404(cliente.get(f"/projetos/{inexistente}/voluntarios"))


def test_c17_c18_projeto_excluido_devolve_404(cliente, projeto):
    """C17, C18."""
    assert cliente.delete(f"/projetos/{projeto}").status_code == 204

    verificar_404(cliente.get(f"/projetos/{projeto}/voluntarios"))


@pytest.mark.parametrize("com_dados", [False, True])
def test_c18_resposta_200_traz_correlation_id(cliente, projeto, com_dados):
    """C18."""
    if com_dados:
        feita(cliente, projeto, "Alice Prado", 100)

    resp = cliente.get(f"/projetos/{projeto}/voluntarios")

    assert resp.status_code == 200, resp.text
    assert resp.headers["x-correlation-id"]


@pytest.mark.parametrize("invalido", ["0", "-1", "abc"])
def test_c19_id_invalido_devolve_400(cliente, projeto, invalido):
    """C19 (decisão D17)."""
    resp = cliente.get(f"/projetos/{invalido}/voluntarios")

    assert resp.status_code == 400, resp.text
    assert resp.headers["content-type"].split(";")[0] == "application/problem+json"
    assert resp.json()["code"] == "parametro_invalido"
