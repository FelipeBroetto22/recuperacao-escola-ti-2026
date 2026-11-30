from decimal import Decimal, ROUND_HALF_UP
import threading
import time


def percentual(realizadas, previstas):
    if previstas == 0:
        return "0.00"
    valor = (Decimal(realizadas) * Decimal(100)) / Decimal(previstas)
    return str(valor.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def paginar(itens, pagina=1, tamanho=10):
    if (isinstance(pagina, bool) or not isinstance(pagina, int)
            or isinstance(tamanho, bool) or not isinstance(tamanho, int)
            or pagina < 1 or tamanho < 1):
        raise ValueError("pagina e tamanho devem ser inteiros maiores ou iguais a 1")
    total = len(itens)
    inicio = (pagina - 1) * tamanho
    fim = inicio + tamanho
    total_paginas = (total + tamanho - 1) // tamanho if total > 0 else 0
    return {
        "dados": itens[inicio:fim],
        "pagina": pagina,
        "tamanho": tamanho,
        "total": total,
        "total_paginas": total_paginas,
    }


def entregar(cliente, url, payload, timeout=3.0, max_tentativas=3, pausa=0.1):
    if timeout is None or timeout <= 0:
        raise ValueError("timeout deve ser positivo")
    if max_tentativas < 1:
        raise ValueError("max_tentativas deve ser pelo menos 1")

    ultimo_erro = None
    for tentativa in range(1, max_tentativas + 1):
        try:
            resposta = cliente.post(url, json=payload, timeout=timeout)
        except (TimeoutError, ConnectionError, OSError) as erro:
            ultimo_erro = erro
        else:
            if 200 <= resposta.status_code < 300:
                return resposta
            if resposta.status_code == 429 or resposta.status_code >= 500:
                ultimo_erro = RuntimeError(
                    f"Falha transitoria HTTP {resposta.status_code} na tentativa {tentativa}"
                )
            else:
                raise RuntimeError(
                    f"Falha permanente HTTP {resposta.status_code} sem nova tentativa"
                )

        if tentativa < max_tentativas:
            time.sleep(pausa * (2 ** (tentativa - 1)))

    raise ultimo_erro


class Agenda:
    def __init__(self):
        self.reservas = []
        self._lock = threading.Lock()

    def reservar(self, sala, inicio, fim, usuario):
        if fim <= inicio:
            raise ValueError("intervalo invalido")
        with self._lock:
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