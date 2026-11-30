# Diagnóstico dos Casos de Debugging (D01 a D04)

Comando para rodar todos os testes de reprodução, borda e regressão:

```bash
pytest debug/test_debug.py -v
```

Referências de histórico: Issue `#6`, PR `#7` (commit `test(red)` reproduzindo as 4 falhas originais e commit `fix(green)` com as correções mínimas em `debug/casos.py`).

---

## D01 — Arredondamento de horas (`CT-01`)

- **Sintoma:** a função devolvia `float` (`26.75` ou `0.0`) em vez de `str` com duas casas decimais e arredondava metades para o par mais próximo (`3.12` em `1/32` ou `2.67` em `2675/100000`) em vez de subir no meio (*half-up*).
- **Hipótese:** o uso de divisão `/` gera ponto flutuante binário (`float`) e o `round()` nativo do Python 3 aplica a regra *round-half-to-even* sobre valores binários aproximados.
- **Evidência:** no teste inicial `test_d01_reproduz_erro_arredondamento_e_formato`, `percentual(2675, 10000)` retornou `26.75` (`float` != `"26.75"`), `percentual(1, 32)` calculou `3.12` em vez de `"3.13"` e `percentual(0, 0)` retornou `0.0` em vez de `"0.00"`.
- **Causa raiz:** representação binária inexata de frações decimais em `float`, uso de `round()` com regra *half-even* e ausência de formatação textual fixa em duas casas.
- **Correção aplicada:** troca do cálculo para `Decimal` (`(Decimal(realizadas) * Decimal(100)) / Decimal(previstas)`) com `quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)` convertido em `str`, retornando `"0.00"` quando `previstas == 0`.

---

## D02 — Paginação que perde registros (`CT-02`)

- **Sintoma:** o primeiro item da lista sumia já na página 1 (`itens[0]` nunca aparecia) e todas as páginas seguintes ficavam deslocadas em uma posição.
- **Hipótese:** erro de deslocamento (*off-by-one*) na fórmula do índice inicial da fatia.
- **Evidência:** em `test_d02_reproduz_perda_do_primeiro_registro`, paginar 5 itens com `pagina=1, tamanho=2` retornou `["item-2", "item-3"]` em vez de `["item-1", "item-2"]`.
- **Causa raiz:** a expressão `inicio = (pagina - 1) * tamanho + 1` somava `+ 1` como se listas em Python começassem no índice `1`, além de não validar `pagina`/`tamanho` menores que `1` nem informar `total_paginas`.
- **Correção aplicada:** remoção do `+ 1` (`inicio = (pagina - 1) * tamanho`), validação de inteiros positivos (`>= 1`, rejeitando booleanos, zero, negativos e strings com `ValueError`) e inclusão de `total_paginas` coerente no retorno.
- **Validar parâmetros vs. página vazia válida:** enviar `pagina=0` ou `tamanho=-5` é erro do cliente na formação da consulta (deve falhar na validação: `ValueError` na função e HTTP `400 parametro_invalido` na API). Já pedir `pagina=5` quando só existem 2 páginas usa parâmetros bem formados sobre um conjunto que pode ter mudado de tamanho; por isso não é erro e retorna `dados: []` com `total` e `total_paginas` reais.

---

## D03 — Retry indiscriminado e resposta ambígua (`CT-03`)

- **Sintoma:** erros de cliente (`400`) eram repetidos 3 vezes sem chance de sucesso, chamadas ficavam sem limite de espera (`timeout=None`) e falhas de rede/servidor terminavam retornando `None` silenciosamente.
- **Hipótese:** filtro amplo demais no status (`>= 400`), captura genérica `except Exception: pass` engolindo falhas e retorno `None` escondendo o erro real de quem chamou.
- **Evidência:** em `test_d03_reproduz_retry_em_400_e_timeout_ausente`, uma resposta `400` disparou 3 chamadas com `timeout=None` e devolveu `None` sem levantar exceção.
- **Causa raiz:** ausência de separação entre falhas permanentes (`4xx` comuns) e transitórias (`429`, `5xx`, rede/timeout), falta de timeout padrão obrigatório e supressão muda de exceções.
- **Correção aplicada:** definição de `timeout=3.0` explícito (rejeitando `None` ou `<= 0`), captura restrita a erros de transporte `(TimeoutError, ConnectionError, OSError)`, retorno imediato em `2xx`, falha imediata sem retry para `4xx` permanentes (exceto `429`), espera exponencial apenas quando ainda há nova tentativa para `429`/`5xx`/rede e relançamento de `ultimo_erro` ao esgotar o limite.

---

## D04 — Check-then-act sob concorrência (`CT-04`)

- **Sintoma:** duas requisições disparadas no mesmo instante conseguiam reservar a mesma sala no mesmo horário, gerando conflito duplicado na lista `self.reservas`.
- **Hipótese:** condição de corrida do tipo *check-then-act* (TOCTOU), pois a leitura de verificação e o `append` acontecem sem exclusão mútua.
- **Evidência:** em `test_d04_reproduz_reserva_duplicada_concorrente`, sincronizando duas threads com `threading.Barrier(2)` para reservar `"Lab 1"` das `10` às `11`, ambas passaram pelo `for` antes do `append` e deixaram `len(agenda.reservas) == 2`.
- **Causa raiz:** entre validar os intervalos existentes e gravar a nova reserva (janela ampliada pelo `time.sleep(0.05)`), outra thread enxerga a lista ainda sem a reserva concorrente.
- **Correção aplicada:** criação de `self._lock = threading.Lock()` no `__init__` e proteção de todo o bloco de verificação + gravação com `with self._lock:`, mantendo a lógica `inicio < reserva["fim"] and fim > reserva["inicio"]` (que permite horários colados onde `fim == inicio`) e validando `fim > inicio`.
- **Por que `threading.Lock` não substitui constraint no banco da API:** um `Lock` em memória só coordena threads dentro do **mesmo processo Python**. Se a API rodar com mais de um worker (ex.: `uvicorn --workers 2`), em mais de um container ou reiniciar, cada processo terá seu próprio `Lock` isolado e deixará passar gravações duplicadas. Por isso, na API real, a garantia final de unicidade e idempotência precisa ficar nas constraints (`UNIQUE`, `PRIMARY KEY`) e transações do banco de dados.