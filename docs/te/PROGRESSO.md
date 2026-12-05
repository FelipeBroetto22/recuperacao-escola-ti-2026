# Progresso das fases

Estado corrente do trabalho. **Quem escreve aqui é a sessão principal**, nunca o `auditor-te` (ele é somente leitura).
O auditor lê este arquivo para saber onde estamos e cola o veredito de cada fase no log abaixo.

Estados da fase: `pendente` · `em andamento` · `auditada-ressalvas` · `fechada`

---

## Quadro

| Fase | Item | Pts | Estado | Fechada em | Veredito |
| --- | --- | --- | --- | --- | --- |
| 0 | Branch + `variante/te.json` | — | em andamento (falta push) | — | — |
| 1 | A — Build reproduzível | 6 | em andamento (lock, Dockerfile e ADR-06 prontos; A5 depende do `compose.yaml` da Fase 2) | — | — |
| 2 | B — Docker Compose | 11 | pendente | — | — |
| 3 | C — Servidor MCP | 16 | pendente | — | — |
| 4 | D — Assistente | 14 | pendente | — | — |
| 5 | E — Injeção indireta | 8 | pendente | — | — |
| 6 | F — Contexto, custo, governança | 8 | pendente | — | — |
| 7 | G — Voluntários com agentes | 11 | pendente | — | — |
| 8 | H — Fluxo no Dify | 6 | pendente | — | — |
| 9 | Fechamento e entrega | — | pendente | — | — |

Pontos auditados como `OK`: **0 / 80**

## Bloqueadores abertos

| # | Bloqueador | Dono | Trava |
| --- | --- | --- | --- |
| 1 | ~~Docker Desktop não instalado~~ **resolvido 05/12**: Docker 29.10.1 / Compose v5.8.1 | — | — |
| 2 | Push: `gh` instalado, falta `gh auth login` como FelipeBroetto22 | Felipe | push da branch e da tag `referencia-2026-12-05`; a entrega (Fase 9) |
| 3 | `conferir.py` ausente no disco | Felipe | R11, validação final de formato |
| 3b | ~~Python não instalado~~ **resolvido 05/12**: Python 3.12.10 | — | — |
| 4 | Conta no Dify Cloud | Felipe | Fase 8 (item H, 6 pts) |
| 5 | Chave Gemini (opcional) | Felipe | só o provedor `gemini`; não trava pontos |

## Decisões em aberto

| # | Decisão | Estado |
| --- | --- | --- |
| 1 | `main` e `trabalho-te` podem divergir no `requirements.txt`? | **resolvida**: sim, o enunciado libera alterar os arquivos e a `main` fica intocada |
| 2 | Como resolver a credencial de push | aguardando Felipe |
| 3 | SDK `mcp` vs. JSON-RPC artesanal | **resolvida**: SDK oficial `mcp 2.3.0` |

## Desvios aceitos do plano

Cada linha aqui registra uma escolha de implementação que divergiu do `PLANO-TRABALHO-TE.md`
**sem** violar `docs/te/REQUISITOS.md`, com o motivo. O plano é atualizado junto.

| # | Fase | Plano dizia | Ficou | Motivo |
| --- | --- | --- | --- | --- |
| 1 | 1 | Causa do item A = deriva de transitivos quebrando a suíte (seção 0.1) | Causa reproduzida = imagem sem a suíte (`no tests ran`, exit 5) **mais** deriva latente de 17 transitivos com avisos de remoção | Em 05/12 a suíte passa com os transitivos atuais; a ADR-06 registra o que foi de fato observado. Correção é a mesma do plano |

---

## Log de auditorias

Em ordem cronológica inversa. Cada entrada é colada do relatório do `auditor-te`.

_(vazio — nenhuma fase fechada)_

## Diário

- **05/12/2026** — Clone em máquina nova; `main` = `1746ad44cd70beefb0fdb0754b942f3c8eb508d8` (conferido).
  Branch `trabalho-te` criada de `1746ad4`; 1º commit `2103723` adiciona só `variante/te.json`.
  Aparato de auditoria commitado em seguida. Push pendente da credencial do Felipe.
  Repo com `core.autocrlf=false` (arquivos em LF, como no remoto — importante para o build Linux).
  Prazo: e-mail até **13/12/2026 23h59** (14/12 é resultado e entrevista).
- **05/12/2026** — Docker, Python e gh instalados. Tag local `referencia-2026-12-05` → `1746ad4` (estado intacto do repo; aguardando login para push).
  Fase 1: diagnóstico do item A, `requirements.in` + lock com hashes (22 pacotes), `Dockerfile` multi-stage, `.dockerignore`, ADR-06.
  `docker run --rm --network none te:testes` → 55 passed; `pip freeze` idêntico ao lock.
