# Ciclo TDD 03 — Atividades, Concorrência de Estado e Relatório Half-Up

- **Issue / PR:** `#12` / `#13`
- **Requisitos cobertos:** `RF-06`, `RF-07`, `RF-08`, `RN-A01..07`, `RNF-04`, `CT-17`, `CT-22..26`
- **Comando executado:** `pytest tests/app/test_atividades.py -v`

## 1. Fase Red (`test(red):`)
- **O que foi feito:** escrita de `tests/app/test_atividades.py` validando limites de horas da variante (`25..800`, múltiplos de `25`), independência da `Idempotency-Key` entre `/projetos` e `/atividades`, filtros `de`/`ate` em fusos diferentes ordenados em UTC, disputa simultânea com `threading.Barrier(2)` na finalização da mesma atividade e cálculo `ROUND_HALF_UP` do relatório ignorando canceladas.
- **Resultado observado:** `12 failed` (`AssertionError: assert 404 == 201` / `422` / `200`).
- **Motivo da falha:** os endpoints de `/atividades` e `/projetos/{id}/relatorio` ainda não existiam em `src/app.py`.

## 2. Fase Green (`feat(green):`)
- **O que foi feito:** implementação de `normalizar_instante_iso()` e `percentual_half_up()` em `src/regras.py` e das rotas de atividades e relatório em `src/app.py`.
- **Resultado observado:** `12 passed` em `tests/app/test_atividades.py` (`49 passed` na suíte total).

## 3. Fase Refactor (`refactor:`)
- **O que foi melhorado:** extração de `consolidar_relatorio()` para `src/regras.py` (isolando a soma e o arredondamento fora da rota HTTP) e `linha_para_atividade()` em `src/app.py` (removendo os dicionários duplicados nas 5 rotas de atividades).
- **Resultado final:** `49 passed` sem regressões.