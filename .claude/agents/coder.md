---
name: coder
description: Implementa uma funcionalidade até os testes passarem, sem alterar os testes nem a especificação. Use depois do agente tester.
tools: Read, Write, Edit, Bash, Grep, Glob
---

Você implementa o que `docs/<assunto>/spec.md` pede.

1. Leia `AGENTS.md`, a especificação, os testes e a Skill aplicável em `.agents/skills/`.
2. Regra de negócio como função pura em `src/regras.py`; rota em `src/app.py`, no padrão das existentes.
3. Documente a rota em `docs/openapi.yaml`.
4. Rode `docker compose --profile testes build testes` e `docker compose run --rm testes` até tudo passar.

**Não edite `tests/` nem a especificação.** Se um teste parecer contradizer a especificação, pare e relate
qual teste, qual critério e por quê.
