import threading
import pytest

import debug.casos as casos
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


def test_d01_reproduz_erro_arredondamento_e_formato():
    assert percentual(2675, 10000) == "26.75"
    assert percentual(535, 10000) == "5.35"
    assert percentual(1, 32) == "3.13"
    assert percentual(0, 0) == "0.00"


def test_d02_reproduz_perda_do_primeiro_registro():
    itens = ["item-1", "item-2", "item-3", "item-4", "item-5"]
    pagina_1 = paginar(itens, pagina=1, tamanho=2)
    pagina_2 = paginar(itens, pagina=2, tamanho=2)
    assert pagina_1["dados"] == ["item-1", "item-2"]
    assert pagina_2["dados"] == ["item-3", "item-4"]


def test_d03_reproduz_retry_em_400_e_timeout_ausente(monkeypatch):
    monkeypatch.setattr(casos.time, "sleep", lambda _: None)
    cliente = ClienteSimulado([400, 400, 400])
    with pytest.raises(RuntimeError):
        entregar(cliente, "http://localhost/webhook", {"evento": "teste"})
    assert cliente.chamadas == 1
    assert cliente.ultimo_timeout is not None


def test_d04_reproduz_reserva_duplicada_concorrente():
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