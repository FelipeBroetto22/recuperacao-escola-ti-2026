# Progresso das fases

Estado corrente do trabalho. **Quem escreve aqui é a sessão principal**, nunca o `auditor-te` (ele é somente leitura).
O auditor lê este arquivo para saber onde estamos e cola o veredito de cada fase no log abaixo.

Estados da fase: `pendente` · `em andamento` · `auditada-ressalvas` · `fechada`

---

## Quadro

| Fase | Item | Pts | Estado | Fechada em | Veredito |
| --- | --- | --- | --- | --- | --- |
| 0 | Branch + `variante/te.json` | — | em andamento (falta push) | — | — |
| 1 | A — Build reproduzível | 6 | pendente | — | — |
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
| 1 | Docker Desktop **não instalado** na máquina atual (05/12) | Felipe | começar as Fases 1 a 8 |
| 2 | Push: credencial da conta FelipeBroetto22 ainda não configurada nesta máquina (`gh` não instalado) | Felipe | o push da Fase 0 e a entrega (Fase 9) |
| 3 | `conferir.py` ausente no disco | Felipe | R11, validação final de formato |
| 3b | Python não instalado no host (só o alias da Store) | Felipe | rodar `python conferir.py` (R11) |
| 4 | Conta no Dify Cloud | Felipe | Fase 8 (item H, 6 pts) |
| 5 | Chave Gemini (opcional) | Felipe | só o provedor `gemini`; não trava pontos |

## Decisões em aberto

| # | Decisão | Estado |
| --- | --- | --- |
| 1 | `main` e `trabalho-te` podem divergir no `requirements.txt`? | **resolvida**: sim, o enunciado libera alterar os arquivos e a `main` fica intocada |
| 2 | Como resolver a credencial de push | aguardando Felipe |
| 3 | SDK `mcp` vs. JSON-RPC artesanal | **resolvida**: SDK oficial `mcp 2.3.0` |

## Desvios aceitos do plano

Nada ainda. Cada linha aqui registra uma escolha de implementação que divergiu do `PLANO-TRABALHO-TE.md`
**sem** violar `docs/te/REQUISITOS.md`, com o motivo. O plano é atualizado junto.

| # | Fase | Plano dizia | Ficou | Motivo |
| --- | --- | --- | --- | --- |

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
