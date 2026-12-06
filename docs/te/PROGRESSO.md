# Progresso das fases

Estado corrente do trabalho. **Quem escreve aqui é a sessão principal**, nunca o `auditor-te` (ele é somente leitura).
O auditor lê este arquivo para saber onde estamos e cola o veredito de cada fase no log abaixo.

Estados da fase: `pendente` · `em andamento` · `auditada-ressalvas` · `fechada`

---

## Quadro

| Fase | Item | Pts | Estado | Fechada em | Veredito |
| --- | --- | --- | --- | --- | --- |
| 0 | Branch + `variante/te.json` | — | fechada | 05/12 | push feito; workflows sem commits |
| 1 | A — Build reproduzível | 6 | fechada | 05/12 | A1–A5 OK |
| 2 | B — Docker Compose | 11 | fechada | 05/12 | B1–B13 OK (B4 e B7 reconferidos na Fase 4) |
| 3 | C — Servidor MCP | 16 | fechada | 05/12 | C1–C16 OK (C12 reauditado) |
| 4 | D — Assistente | 14 | fechada | 05/12 | D1–D18 OK |
| 5 | E — Injeção indireta | 8 | fechada | 05/12 | E1–E8 OK (E7 reauditado) |
| 6 | F — Contexto, custo, governança | 8 | fechada | 05/12 | F1–F12 OK (F2 e F12 reauditados) |
| 7 | G — Voluntários com agentes | 11 | fechada | 05/12 | G1–G16 OK |
| 8 | H — Fluxo no Dify | 6 | fechada | 05/12 | H1–H11 OK |
| 9 | Fechamento e entrega | — | fechada | 06/12 | 8 comandos em clone do GitHub e `conferir.py` 19/19; falta só o e-mail |

Pontos auditados como `OK`: **80 / 80**

## Bloqueadores abertos

| # | Bloqueador | Dono | Trava |
| --- | --- | --- | --- |
| 1 | ~~Docker Desktop não instalado~~ **resolvido 05/12**: Docker 29.10.1 / Compose v5.8.1 | — | — |
| 2 | ~~Push sem credencial~~ **resolvido 05/12**: `gh` logado como FelipeBroetto22 | — | — |
| 3 | `conferir.py` ausente no disco | Felipe | R11, validação final de formato |
| 3b | ~~Python não instalado~~ **resolvido 05/12**: Python 3.12.10 | — | — |
| 4 | ~~Conta no Dify Cloud~~ **resolvido 05/12** | — | — |
| 5 | Chave Gemini (opcional) | Felipe | só o provedor `gemini`; não trava pontos |

## Decisões em aberto

| # | Decisão | Estado |
| --- | --- | --- |
| 1 | `main` e `trabalho-te` podem divergir no `requirements.txt`? | **resolvida**: sim, o enunciado libera alterar os arquivos e a `main` fica intocada |
| 2 | Como resolver a credencial de push | **resolvida**: `gh auth login` |
| 3 | SDK `mcp` vs. JSON-RPC artesanal | **resolvida**: SDK oficial `mcp 2.3.0` |

## Desvios aceitos do plano

Cada linha aqui registra uma escolha de implementação que divergiu do `PLANO-TRABALHO-TE.md`
**sem** violar `docs/te/REQUISITOS.md`, com o motivo. O plano é atualizado junto.

| # | Fase | Plano dizia | Ficou | Motivo |
| --- | --- | --- | --- | --- |
| 1 | 1 | Causa do item A = deriva de transitivos quebrando a suíte (seção 0.1) | Causa reproduzida = imagem sem a suíte (`no tests ran`, exit 5) **mais** deriva latente de 17 transitivos com avisos de remoção | Em 05/12 a suíte passa com os transitivos atuais; a ADR-06 registra o que foi de fato observado. Correção é a mesma do plano |
| 2 | 3 | SDK `mcp` direto sobre stdio | SDK mais uma camada que entrega uma requisição por vez | O SDK descarta chamadas em andamento no fim da entrada (ADR-07) |

---

## Log de auditorias

Em ordem cronológica inversa. Cada entrada é colada do relatório do `auditor-te`.

### 05/12/2026 — Fechamento, bloco R

APROVADA COM RESSALVAS: 8 OK · R8 PARCIAL (`FONTES.md` em rascunho, sem commit) · R10, R11 NV.
- 8 comandos rodados em clone novo de `8767787` pela sessão principal: todos com saída 0, 174 testes. **Repetir no commit final.**
- `conferir.py` não está disponível.

### 05/12/2026 — Fase 7 (G) + bloco R

G1–G16 OK; 23 defeitos do auditor: 19 detectados e 4 sobreviventes (2 equivalentes; `casefold`→`lower` e `NFKD`→`NFD` sem teste que distinga).
- Menores, não corrigidos: id gigante devolve 500 (já ocorria em `/relatorio` e `/projetos/{id}`); NFKD iguala `Ana²` e `Ana2`; `ø` e `ł` não são igualados a `o` e `l`.
- R8, R9 NAO; R10, R11 NV. Refazer a medição de `docs/custo.md` no fechamento.

### 05/12/2026 — Fase 6 (F) + bloco R

APROVADA COM RESSALVAS: 10 OK · 2 PARCIAL (F2, F12).
- Corrigidos e reauditados em `7eb263e`: **F2 e F12 OK**, item F com 12 de 12.
- A medição de `docs/custo.md` envelhece quando arquivos mudam: **refazer no fechamento**.
- R8, R9 pendentes; R10 NV (clone novo).

### 05/12/2026 — Fase 5 (E) + bloco R

APROVADA COM RESSALVAS: 7 OK · 1 PARCIAL (E7), com mutações confirmando que o teste de ataque falha sem a proteção.
- E7: `docs/seguranca.md` atribuía a descrição do projeto ao `consultar_parceiro`. Corrigido em `289f443` e reauditado: **E7 OK**, item E com 8 de 8.
- R8, R9, R10 NAO (`FONTES.md`, README, `contar_tokens.py`); R11 NV.

### 05/12/2026 — Fase 4 (D), B4, B7 + bloco R

APROVADA COM RESSALVAS: D1–D18 OK; B4, B7 e R6 OK.
- `gemini` só testado com respostas simuladas (sem chave).
- Para a Fase 5: nenhum teste falha se a recusa de ferramenta for removida; a recusa ainda não é registrada em stderr; falta `guardas.py`.
- Teste do custo reforçado depois da auditoria.
- R8, R10, R11 NAO; R9 PARCIAL (pendências de fases futuras, `FONTES.md`, README e `conferir.py`).

### 05/12/2026 — Fase 3 (C) + bloco R

APROVADA COM RESSALVAS: C com 15 OK · 1 PARCIAL (C12).
- C12: `inicio` nos limites do calendário gerava `OverflowError` em vez de `isError: true`. **Corrigido** depois da auditoria, com dois casos novos no teste Reauditoria em `50f81e2`: **C12 OK**, item C com 16 de 16.
- Menores, não corrigidos: linha impossível de interpretar é descartada sem resposta de erro; entrada com BOM UTF-8 não é respondida.
- R8 NAO (`FONTES.md`), R9 PARCIAL (README sem o MCP), R10 e R11 NV.

### 05/12/2026 — Fase 8 (H) + bloco R

APROVADA COM RESSALVAS: 17 OK · 1 PARCIAL · 2 NAO · 2 NV (22).
- H1–H11 OK (leitura do DSL e execução local do código dos nós com ViaCEP real; execução na tela do Dify é relato da sessão principal).
- R1–R5, R7 OK. R6, R11 NV. R9 PARCIAL. R8, R10 NAO.
- Opcional (nota da época, já tratada em parte pelo DSL exportado): o nó ViaCEP agora tem 2 retentativas e o nó "Validar resposta" trata status diferente de 200 e JSON inválido; falha de conexão após as retentativas ainda encerra a iteração (`terminated`).

### 05/12/2026 — Fases 1 e 2 + bloco R (auditor em subagente, instruções de `auditor-te.md`)

APROVADA COM RESSALVAS: 22 OK · 2 PARCIAL · 2 NAO · 3 NV (29).
- A1–A5 OK. B1–B3, B5, B6, B8–B13 OK. R1–R5, R7 OK.
- B4 NV, B7 PARCIAL, R6 NV: reconferir na Fase 4 (assistente).
- R8 NAO (`FONTES.md`), R9 PARCIAL (README), R10 NAO (fases pendentes), R11 NV (`conferir.py` ausente).
- Risco: nenhum serviço roda `python -m src.integracoes --loop`; o webhook só é entregue manualmente (decidir).

## Diário

- **05/12/2026** — Clone em máquina nova; `main` = `1746ad44cd70beefb0fdb0754b942f3c8eb508d8` (conferido).
  Branch `trabalho-te` criada de `1746ad4`; 1º commit `2103723` adiciona só `variante/te.json`.
  Aparato de auditoria commitado em seguida. Push pendente da credencial do Felipe.
  Repo com `core.autocrlf=false` (arquivos em LF, como no remoto — importante para o build Linux).
  Prazo: e-mail até **13/12/2026 23h59** (14/12 é resultado e entrevista).
- **05/12/2026** — Docker, Python e gh instalados. Tag local `referencia-2026-12-05` → `1746ad4` (estado intacto do repo; aguardando login para push).
  Fase 1: diagnóstico do item A, `requirements.in` + lock com hashes (22 pacotes), `Dockerfile` multi-stage, `.dockerignore`, ADR-06.
  `docker run --rm --network none te:testes` → 55 passed; `pip freeze` idêntico ao lock.
- **05/12/2026** — Push da tag `referencia-2026-12-05` e da branch `trabalho-te` (`ebdfaef`). Workflows `setup` e `aplicar-prova` rodaram com sucesso e não commitaram nada; `main` segue em `1746ad4`.
- **05/12/2026** — Item H: DSL importado no Dify Cloud por URL; testes manuais (3 CEPs + 1 inexistente, texto sem CEP, 6 CEPs → 5) passaram. `dify/ceps.yml` agora é o `app.yaml` exportado pelo Dify (pacote `.ifpkg`).
