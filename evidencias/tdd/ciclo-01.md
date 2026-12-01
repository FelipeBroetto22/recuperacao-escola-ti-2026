# Ciclo TDD 01 — CRUD de Parceiros e Integração ViaCEP

- **Issue / PR:** `#8` / `#9`
- **Requisitos cobertos:** `RF-01`, `RF-02`, `RF-03`, `RN-P01..07`, `RNF-01..03`, `CT-05..13`
- **Comando executado:** `pytest tests/app/test_parceiros.py -v`

## 1. Fase Red (`test(red):`)
- **O que foi feito:** escrita da suíte `tests/app/test_parceiros.py` cobrindo `/saude`, `application/problem+json`, `X-Correlation-ID`, CRUD de parceiros, unicidade concorrente de e-mail e os 8 cenários simulados de ViaCEP contra `src/app.py` ainda sem rotas.
- **Resultado observado:** `10 failed` (`AssertionError: assert 404 == 200` / `201` / `400`).
- **Motivo da falha:** nenhum endpoint nem handler de erro havia sido registrado ainda no FastAPI.

## 2. Fase Green (`feat(green):`)
- **O que foi feito:** implementação mínima de `src/banco.py` (SQLite com `WAL`, `FOREIGN KEY` e `BEGIN IMMEDIATE`), `src/regras.py`, `src/integracoes.py` (consulta de CEP com `httpx`, timeout explícito e 1 retry em `5xx`/rede) e rotas `/saude` + `/parceiros` em `src/app.py`.
- **Resultado observado:** `10 passed` em `tests/app/test_parceiros.py` (`28 passed` na suíte total junto com `debug/`).

## 3. Fase Refactor (`refactor:`)
- **O que foi melhorado:** extração de `ParceiroBase` + `linha_para_parceiro()` em `src/app.py` (eliminando 5 blocos repetidos de montagem de dicionário) e criação de `envelope_paginacao()` em `src/regras.py` para reaproveitar em projetos e atividades.
- **Resultado final:** `28 passed` sem quebrar nenhum teste.