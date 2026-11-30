import threading
import pytest

from debug.casos import Agenda, entregar, paginar, percentual


class RespostaSimulada:
    def __init__(self, status_code):
        self.status_code = status_code


class ClienteSimulado:
    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.chamadas = 0
        self.ultimo_timeout = None

    def post(self, url, json, timeout=None):
        self.chamadas += 1
        self.ultimo_timeout = timeout
        item = self.respostas.pop(0)
        if isinstance(item, Exception):
            raise item
        return RespostaSimulada(item)


def test_d01_casos_base_e_previstas_zero():
    assert percentual(2675, 10000) == "26.75"
    assert percentual(535, 10000) == "5.35"
    assert percentual(1, 32) == "3.13"
    assert percentual(0, 0) == "0.00"
    assert percentual(0, 500) == "0.00"


def test_d01_bordas_adjacentes_ao_arredondamento():
    assert percentual(3124, 100000) == "3.12"
    assert percentual(3125, 100000) == "3.13"
    assert percentual(3126, 100000) == "3.13"
    assert percentual(2675, 100000) == "2.68"
    assert percentual(100, 100) == "100.00"


def test_d02_paginas_sequenciais_sem_perder_primeiro_item():
    itens = ["item-1", "item-2", "item-3", "item-4", "item-5"]
    pagina_1 = paginar(itens, pagina=1, tamanho=2)
    pagina_2 = paginar(itens, pagina=2, tamanho=2)
    pagina_3 = paginar(itens, pagina=3, tamanho=2)

    assert pagina_1["dados"] == ["item-1", "item-2"]
    assert pagina_1["total"] == 5
    assert pagina_1["total_paginas"] == 3
    assert pagina_2["dados"] == ["item-3", "item-4"]
    assert pagina_3["dados"] == ["item-5"]


def test_d02_pagina_alem_do_fim_e_lista_vazia():
    alem = paginar(["a", "b", "c"], pagina=5, tamanho=2)
    assert alem == {
        "dados": [],
        "pagina": 5,
        "tamanho": 2,
        "total": 3,
        "total_paginas": 2,
    }

    vazia = paginar([], pagina=1, tamanho=10)
    assert vazia["dados"] == []
    assert vazia["total"] == 0
    assert vazia["total_paginas"] == 0


@pytest.mark.parametrize(
    "pagina,tamanho",
    [(0, 10), (-1, 10), (1, 0), (1, -5), ("1", 10), (True, 10), (1, False)],
)
def test_d02_parametros_invalidos_levantam_erro(pagina, tamanho):
    with pytest.raises(ValueError):
        paginar(["a", "b"], pagina=pagina, tamanho=tamanho)


def test_d03_erro_400_nao_repete_e_define_timeout():
    cliente = ClienteSimulado([400, 200])
    with pytest.raises(RuntimeError, match="400"):
        entregar(cliente, "http://localhost/webhook", {"id": 1}, pausa=0)
    assert cliente.chamadas == 1
    assert cliente.ultimo_timeout == 3.0


def test_d03_sucesso_apos_falha_500_e_429():
    cliente_500 = ClienteSimulado([500, 200])
    resposta_500 = entregar(cliente_500, "http://localhost/webhook", {"id": 1}, pausa=0)
    assert resposta_500.status_code == 200
    assert cliente_500.chamadas == 2

    cliente_429 = ClienteSimulado([429, 429, 202])
    resposta_429 = entregar(cliente_429, "http://localhost/webhook", {"id": 2}, pausa=0)
    assert resposta_429.status_code == 202
    assert cliente_429.chamadas == 3


def test_d03_esgota_tentativas_em_500_e_em_timeout():
    cliente_500 = ClienteSimulado([500, 500, 500])
    with pytest.raises(RuntimeError, match="500"):
        entregar(cliente_500, "http://localhost/webhook", {"id": 1}, pausa=0)
    assert cliente_500.chamadas == 3

    cliente_timeout = ClienteSimulado([
        TimeoutError("tempo esgotado"),
        TimeoutError("tempo esgotado"),
        TimeoutError("tempo esgotado"),
    ])
    with pytest.raises(TimeoutError, match="tempo esgotado"):
        entregar(cliente_timeout, "http://localhost/webhook", {"id": 2}, pausa=0)
    assert cliente_timeout.chamadas == 3


def test_d03_recupera_apos_timeout_e_rejeita_timeout_nulo():
    cliente = ClienteSimulado([TimeoutError("falha temporaria"), 200])
    resposta = entregar(cliente, "http://localhost/webhook", {"id": 3}, pausa=0)
    assert resposta.status_code == 200
    assert cliente.chamadas == 2

    with pytest.raises(ValueError):
        entregar(cliente, "http://localhost/webhook", {"id": 3}, timeout=None)


def test_d04_concorrencia_deterministica_com_barreira():
    agenda = Agenda()
    barreira = threading.Barrier(2)
    erros = []

    def tentar_reservar(usuario):
        barreira.wait()
        try:
            agenda.reservar("Lab 1", 10, 11, usuario)
        except ValueError as erro:
            erros.append(str(erro))

    t1 = threading.Thread(target=tentar_reservar, args=("Voluntaria Ana",))
    t2 = threading.Thread(target=tentar_reservar, args=("Voluntario Bruno",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert len(agenda.reservas) == 1
    assert len(erros) == 1
    assert erros[0] == "conflito"


def test_d04_horarios_adjacentes_sao_permitidos():
    agenda = Agenda()
    agenda.reservar("Lab 1", 10, 11, "Voluntaria Ana")
    agenda.reservar("Lab 1", 11, 12, "Voluntario Bruno")
    agenda.reservar("Lab 1", 9, 10, "Voluntario Carlos")
    assert len(agenda.reservas) == 3


def test_d04_salas_diferentes_e_conflito_parcial():
    agenda = Agenda()
    agenda.reservar("Lab 1", 14, 16, "Voluntaria Ana")
    agenda.reservar("Lab 2", 14, 16, "Voluntario Bruno")
    assert len(agenda.reservas) == 2

    with pytest.raises(ValueError, match="conflito"):
        agenda.reservar("Lab 1", 15, 17, "Voluntario Carlos")

    with pytest.raises(ValueError, match="intervalo invalido"):
        agenda.reservar("Lab 1", 16, 16, "Voluntaria Diana")