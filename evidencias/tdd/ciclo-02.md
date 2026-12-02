# Ciclo TDD 02 — Projetos e Idempotency-Key Atômica

- **Issue / PR:** `#10` / `#11`
- **Requisitos cobertos:** `RF-04`, `RF-05`, `RN-J01..08`, `RNF-04`, `CT-14..21`
- **Comando executado:** `pytest tests/app/test_projetos.py -v`

## 1. Fase Red (`test(red):`)
- **O que foi feito:** criação de `tests/app/test_projetos.py` validando `Idempotency-Key` (ausência, tamanho, replay por JSON canônico, conflito `409`, expiração após 24h, escopo por rota e duas chamadas simultâneas com `threading.Barrier(2)`) além das transições de status `rascunho -> ativo -> encerrado`.
- **Resultado observado:** `9 failed` (`AssertionError: assert 404 == 201` / `422` / `409`).
- **Motivo da falha:** as rotas `/projetos` e a gravação na tabela `idempotencia` ainda não estavam implementadas.

## 2. Fase Green (`feat(green):`)
- **O que foi feito:** implementação do hash SHA-256 canônico em `src/regras.py` e das rotas de `/projetos` em `src/app.py` rodando dentro de `BEGIN IMMEDIATE` no SQLite.
- **Resultado observado:** `9 passed` em `tests/app/test_projetos.py` (`37 passed` na suíte total).

## 3. Fase Refactor (`refactor:`)
- **O que foi melhorado:** extração de `executar_operacao_idempotente()` para `src/regras.py` (pronta para ser reutilizada em atividades e na publicação do webhook) e `linha_para_projeto()` + `validar_parceiro_ativo()` em `src/app.py`.
- **Resultado final:** `37 passed` mantendo todos os testes verdes.