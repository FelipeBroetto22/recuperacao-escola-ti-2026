# Checklist Final de Revisão e Validação da Entrega

Comandos executados na revisão final:

```bash
pytest -v
python -m src.mocks_locais --roteiro
```

Resultados observados localmente:
- `pytest -v`: **`55 passed`** (`18` execuções em `debug/test_debug.py` + `37` execuções em `tests/app/`), 100% sem acesso à internet.
- `python -m src.mocks_locais --roteiro`: **`12/12 [OK]`** cobrindo todos os cenários do roteiro mínimo de aceite da Seção 31.

## Conferência por Critério da Rubrica

### A — SDD e Arquitetura (15 pts)
- [x] Requisitos (`RF-01..10`, `RNF-01..07`) e 22 regras (`RN-P`, `RN-J`, `RN-A`) com critérios mensuráveis em `docs/spec.md`.
- [x] Rastreabilidade até testes (`CT-01..32`), issues (`#2` a `#16`) e PRs (`#3` a `#17`) atualizada em `docs/tasks.md` e `docs/tests.md`.
- [x] Contrato OpenAPI 3.1 completo em `docs/openapi.yaml` com todos os 22 endpoints, headers e `application/problem+json`.
- [x] Modelo de dados SQLite com chaves estrangeiras, `UNIQUE` e chave composta documentado em `docs/plan.md`.
- [x] Cinco ADRs completos em `docs/adr/ADR-01` a `ADR-05`.

### B — CRUD e Regras de Negócio (20 pts)
- [x] CRUDs completos de parceiros, projetos e atividades, além de `/saude`, `/relatorio`, `/publicacao` e `/integracoes/eventos/{evento_id}`.
- [x] Paginação (`LIMITE_PAGINACAO=10`), filtros combinados e ordenação (`inicio ASC, id ASC` em atividades) funcionando juntos.
- [x] Relatório consolidado em centésimos de hora ignorando canceladas e arredondando `ROUND_HALF_UP` com `Decimal`.
- [x] Persistência confirmada após reinício no mesmo arquivo SQLite.

### C — TDD e Testes (15 pts)
- [x] Três ciclos completos `test(red):` -> `feat(green):` -> `refactor:` registrados no Git e em `evidencias/tdd/ciclo-01.md`, `ciclo-02.md` e `ciclo-03.md`.
- [x] Mais de 30 casos automatizados significativos em `tests/app/` (`37` execuções na API + `18` em `debug/`), cobrindo integração HTTP/SQLite, concorrência e bordas.
- [x] Suíte 100% independente de internet e `HEAD` final verde.

### D — Debugging (10 pts)
- [x] Casos `D01` a `D04` com commit `test(red)` reproduzindo a falha antes da correção `fix(green)`.
- [x] Causa raiz, evidências e perguntas conceituais documentadas em `debug/diagnostico.md`.

### E — Integrações e Resiliência (15 pts)
- [x] ViaCEP com servidor local simulado, timeout explícito, até 1 retry em `5xx`/rede e atomicidade sem gravação parcial.
- [x] `Idempotency-Key` persistida por 24h, isolada por rota, comparada por hash SHA-256 canônico e segura sob `threading.Barrier(2)`.
- [x] Outbox sobrevivendo a reinício e worker de webhook com `HMAC-SHA256`, `hmac.compare_digest`, `Retry-After` limitado ao teto e sem repetir `400`.
- [x] Zero exposição de segredos, endereços completos, SQL ou stack traces nos logs e erros.

### F — GitHub e SDLC (10 pts)
- [x] 8 issues significativas (`#2`, `#4`, `#6`, `#8`, `#10`, `#12`, `#14`, `#16`) e 8 PRs revisados e integrados (`#3`, `#5`, `#7`, `#9`, `#11`, `#13`, `#15`, `#17`).
- [x] Trabalho distribuído em 6 dias diferentes dentro da janela de 10.080 minutos.
- [x] Caminhos protegidos (`.github/`, `scripts/`, `docs/REGRAS.md`, `docs/TRACKS.md`, `tests/public/`, `contrato.json`, `rubrica.json`, `track.json`, `ENUNCIADO.md`, `variante/params.json`) intactos.

### G — Pesquisa Aplicada (5 pts), Containerfile (5 pts) e README (5 pts)
- [x] Todas as 14 missões (`P01` a `P14`) respondidas em `docs/pesquisa.md` com duas fontes confrontadas em cada missão e aplicações localizáveis.
- [x] `FONTES.md` completo, numerado e sem placeholders.
- [x] `Containerfile` na porta `8080` com usuário não-root, volume `/data`, `HEALTHCHECK` e `.dockerignore`.
- [x] `README.md` reescrito para a solução e `.env.example` contendo apenas dados fictícios.