import threading
import time


def percentual(realizadas, previstas):
    if previstas == 0:
        return 0.0
    return round((realizadas / previstas) * 100, 2)


def paginar(itens, pagina=1, tamanho=10):
    inicio = (pagina - 1) * tamanho + 1
    fim = inicio + tamanho
    return {
        "dados": itens[inicio:fim],
        "pagina": pagina,
        "tamanho": tamanho,
        "total": len(itens),
    }


def entregar(cliente, url, payload):
    for tentativa in range(3):
        try:
            resposta = cliente.post(url, json=payload, timeout=None)
            if resposta.status_code >= 400:
                time.sleep(1)
                continue
            return resposta
        except Exception:
            pass
    return None


class Agenda:
    def __init__(self):
        self.reservas = []

    def reservar(self, sala, inicio, fim, usuario):
        for reserva in self.reservas:
            if (reserva["sala"] == sala and inicio < reserva["fim"]
                    and fim > reserva["inicio"]):
                raise ValueError("conflito")
        time.sleep(0.05)
        self.reservas.append({
            "sala": sala,
            "inicio": inicio,
            "fim": fim,
            "usuario": usuario,
        })