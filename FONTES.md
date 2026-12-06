# FONTES.md — Declaração de uso de IA e fontes

**Nome / RA:** Felipe Broetto Araujo — 23167564-2

## Trabalho de Tecnologias Emergentes

### Uso de IA: ferramenta e finalidade

| Ferramenta | Finalidade |
| --- | --- |
| Claude Code (Anthropic), com modelos Claude | Agente de desenvolvimento: planejamento, código, testes, execução de comandos, documentação e commits dos itens A a H |
| Subagentes do Claude Code (`spec`, `tester`, `coder`) | Especificação, testes e implementação do item G, com as definições em `.claude/agents/` |
| Subagente revisor do Claude Code (`auditor-te`) | Revisão somente leitura de cada fase |
| Dify Cloud | Plataforma do fluxo do item H |

### Sites consultados

| # | URL | O que foi consultado | Onde aparece |
| --- | --- | --- | --- |
| 1 | https://aistudio.google.com/docs/pricing | Identificadores de modelos Gemini | `src/assistente/provedores.py`, `docs/adr/ADR-08-assistente.md` |
| 2 | https://aistudio.google.com/api-reference/generate-content | Formato de `generateContent` com chamada de função | `src/assistente/provedores.py` |
| 3 | https://aistudio.google.com/docs/function-calling | Devolução de chamadas de função e `thoughtSignature` | `src/assistente/provedores.py` |
| 4 | https://aistudio.google.com/docs/models | Conferência do identificador do modelo na revisão | `src/assistente/provedores.py` |

## Histórico: declaração da avaliação anterior

> O conteúdo abaixo é da avaliação anterior deste repositório, com as regras daquela prova, e foi mantido
> como estava.

## 1. Sites / documentação consultados

> [!NOTE]
> **Só contam linhas numeradas da tabela** (`| 1 | <URL> | ...`). Links em
> texto corrido — inclusive o exemplo logo abaixo — **não são contados**
> como fonte declarada.

| # | URL | O que foi consultado | Onde aparece no entregável |
| --- | --- | --- | --- |
| 1 | https://github.com/github/spec-kit | Estrutura de artefatos SDD (constitution, spec, plan e tasks) | `docs/tasks.md`, `docs/constitution.md` e `docs/pesquisa.md` (P01) |
| 2 | https://martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html | Comparação de níveis de uso de especificação viva no projeto | `docs/pesquisa.md` (P01) |
| 3 | https://www.atlassian.com/git/tutorials/comparing-workflows/feature-branch-workflow | Funcionamento de feature branches vs fluxos com develop | `docs/pesquisa.md` (P12) |
| 4 | https://docs.github.com/en/get-started/using-github/github-flow | Uso de branches curtas e PRs direto na main | `docs/pesquisa.md` (P12) e fluxo de PRs |
| 5 | https://www.rfc-editor.org/rfc/rfc9457 | Campos do formato `application/problem+json` para respostas de erro | `docs/constitution.md`, `src/app.py` e `docs/pesquisa.md` (P03) |
| 6 | https://www.rfc-editor.org/rfc/rfc9110 | Semântica dos códigos HTTP e cabeçalho `Retry-After` | `docs/spec.md`, `src/integracoes.py` e `docs/pesquisa.md` (P04, P08) |
| 7 | https://viacep.com.br/ | Formato da URL de consulta de CEP e retorno `{"erro": true}` | `docs/spec.md`, `docs/plan.md` e `src/integracoes.py` |
| 8 | https://docs.python.org/3.12/library/decimal.html | Arredondamento `ROUND_HALF_UP` sem ponto flutuante para percentuais | `docs/constitution.md`, `debug/casos.py`, `src/regras.py` e `docs/pesquisa.md` (P05) |
| 9 | https://docs.python.org/3.12/library/sqlite3.html | Conexão nativa com SQLite, `IntegrityError` e queries parametrizadas com `?` | `docs/constitution.md`, `src/banco.py` e `docs/pesquisa.md` (P11) |
| 10 | https://www.sqlite.org/lang_createtable.html | Regras de `UNIQUE`, `PRIMARY KEY` composta e `FOREIGN KEY` no SQLite | `docs/plan.md`, `src/banco.py` e `docs/pesquisa.md` (P11) |
| 11 | https://www.sqlite.org/lang_transaction.html | Isolamento e transações `BEGIN IMMEDIATE` no SQLite sob escritas concorrentes | `docs/plan.md`, `src/banco.py` e `docs/pesquisa.md` (P09) |
| 12 | https://martinfowler.com/articles/practical-test-pyramid.html | Divisão entre testes de unidade, integração e servidores locais simulados | `docs/tests.md` e `docs/pesquisa.md` (P07) |
| 13 | https://docs.pytest.org/en/stable/how-to/tmp_path.html | Uso de diretórios temporários isolados por teste para o arquivo SQLite | `docs/tests.md` e `tests/app/test_parceiros.py` |
| 14 | https://docs.github.com/pt/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax | Guia em português de formatação Markdown no GitHub (tabelas e checklists) | Arquivos `.md` em `docs/`, issues e PRs |
| 15 | https://adr.github.io/ | Formato e estrutura de Architecture Decision Records (ADRs) | `docs/adr/ADR-01` até `ADR-05` |
| 16 | https://developer.mozilla.org/pt-BR/docs/Web/HTTP/Reference/Status | Consulta em português dos códigos de status HTTP | `docs/spec.md`, `docs/adr/ADR-05-formato-tratamento-erros.md` e `docs/pesquisa.md` (P04) |
| 17 | https://fastapi.tiangolo.com/pt/tutorial/handling-errors/ | Documentação em português do FastAPI sobre tratamento de erros | `docs/adr/ADR-05-formato-tratamento-erros.md` e `src/app.py` |
| 18 | https://fastapi.tiangolo.com/pt/tutorial/testing/ | Documentação em português do FastAPI sobre testes locais | `docs/adr/ADR-02-estrategia-testes.md` e `tests/app/test_parceiros.py` |
| 19 | https://aws.amazon.com/pt/builders-library/timeouts-retries-and-backoff-with-jitter/ | Artigo em português sobre timeout, backoff exponencial e jitter | `docs/adr/ADR-04-retentativas-webhook.md`, `src/integracoes.py` e `docs/pesquisa.md` (P08) |
| 20 | https://spec.openapis.org/oas/v3.1.0.html | Estrutura oficial do OpenAPI 3.1.0, campos nulos e uso de `oneOf` | `docs/openapi.yaml` e `docs/pesquisa.md` (P02) |
| 21 | https://yaml.org/spec/1.2.2/ | Regras de indentação, listas e mapeamentos na sintaxe YAML | `docs/openapi.yaml` |
| 22 | https://swagger.io/docs/specification/v3_0/basic-structure/ | Organização de `paths`, `components` e reaproveitamento com `$ref` em YAML | `docs/openapi.yaml` e `docs/pesquisa.md` (P02) |
| 23 | https://editor.swagger.io/ | Validação visual e conferência de sintaxe do contrato OpenAPI | `docs/openapi.yaml` |
| 24 | https://docs.python.org/3.12/tutorial/floatingpoint.html | Limitações de ponto flutuante binário e imprecisão em `round()` | `debug/diagnostico.md` e `docs/pesquisa.md` (P05) |
| 25 | https://martinfowler.com/bliki/TestDrivenDevelopment.html | Papel das fases Red, Green e Refactor no TDD | `docs/pesquisa.md` (P06) |
| 26 | https://docs.pytest.org/en/stable/how-to/assert.html | Uso de `assert` e `pytest.raises` para validar erros esperados | `debug/test_debug.py` e `docs/pesquisa.md` (P06) |
| 27 | https://www.rfc-editor.org/rfc/rfc7807 | Versão anterior do Problem Details comparada com a RFC 9457 | `docs/pesquisa.md` (P03) |
| 28 | https://docs.python.org/3.12/library/http.server.html | Servidor HTTP local em `127.0.0.1` para simular ViaCEP e Webhook sem internet | `tests/app/test_parceiros.py`, `tests/app/test_webhook.py`, `src/mocks_locais.py` e `docs/pesquisa.md` (P07) |
| 29 | https://www.python-httpx.org/advanced/timeouts/ | Configuração explícita de timeout de conexão e leitura no cliente HTTPX | `src/integracoes.py` |
| 30 | https://datatracker.ietf.org/doc/html/draft-ietf-httpapi-idempotency-key-header | Especificação do cabeçalho `Idempotency-Key`, escopo por rota e conflito de payload | `docs/adr/ADR-03-idempotencia.md`, `src/regras.py` e `docs/pesquisa.md` (P09) |
| 31 | https://docs.pydantic.dev/latest/concepts/validators/ | Uso de `@field_validator` e `@model_validator` para regras condicionais de campos | `src/app.py` (`AtividadeStatusPatch`) |
| 32 | https://docs.python.org/3.12/library/hmac.html | Geração de `HMAC-SHA256` e comparação segura com `hmac.compare_digest` | `src/integracoes.py` e `docs/pesquisa.md` (P10) |
| 33 | https://docs.github.com/pt/webhooks/using-webhooks/validating-webhook-deliveries | Validação de entregas de webhook sobre o corpo bruto e proteção contra replay | `src/integracoes.py`, `tests/app/test_webhook.py` e `docs/pesquisa.md` (P10) |
| 34 | https://docs.python.org/3.12/library/logging.html | Níveis de log e registro estruturado com `correlation_id` em Python | `src/app.py`, `src/integracoes.py` e `docs/pesquisa.md` (P14) |
| 35 | https://owasp.org/API-Security/editions/2023/en/0x11-t10/ | Boas práticas OWASP para não expor segredos, stack traces ou dados sensíveis | `src/app.py`, `src/integracoes.py` e `docs/pesquisa.md` (P14) |
| 36 | https://docs.docker.com/build/building/best-practices/ | Cache de camadas, `.dockerignore` e execução sem usuário `root` em containers | `Containerfile`, `.dockerignore` e `docs/pesquisa.md` (P13) |
| 37 | https://docs.docker.com/engine/storage/volumes/ | Persistência de dados e permissões de diretório em volumes montados (`/data`) | `Containerfile`, `README.md` e `docs/pesquisa.md` (P13) |

*(Ex.: `https://docs.oracle.com/...` → sintaxe de `Optional` → `plan.md` na
seção de decisões. Esse link é ILUSTRATIVO — fora de linha numerada não
conta. Se nenhum site foi consultado, escreva: **"Nenhum site consultado."**)*

## 2. Uso de IA — **somente como consulta**

> [!WARNING]
> Usar IA **como agente** (ela edita arquivos, executa comandos, roda testes no
> seu lugar) é **proibido** e zera a prova. Usar IA como consulta (perguntas,
> explicações de conceito, revisão pontual, trechos que você copiou e entende) é
> permitido **desde que**:

1. a conversa seja **compartilhada** (botão Share) e o link fique **público**
   (ou acessível ao professor);
2. o link seja registrado abaixo, indicando **onde** o conteúdo foi usado;
3. você seja capaz de **explicar qualquer trecho** que a IA produziu — na
   dúvida, o professor pede o link e pergunta sobre o código.[^plagio]

| # | Link público da conversa | Onde o conteúdo foi usado |
| --- | --- | --- |
| 1 | https://share.gemini.google/U2Lwm3EOPL96 | Geração e explicação da sintaxe do diagrama ER em Mermaid das 5 tabelas (`docs/plan.md`) |
| 2 | https://share.gemini.google/l6y5tVqVnOhI | Consulta sobre `BEGIN IMMEDIATE` vs `SELECT` concorrente no SQLite, hash canônico JSON (`sort_keys=True`) e escopo por rota na `Idempotency-Key` (`src/banco.py`, `src/regras.py` e `src/app.py`) |
| 3 | https://share.gemini.google/ni5CrRmFN4kS | Continuação da consulta sobre normalização de datas ISO-8601 em UTC com largura fixa para `ORDER BY` no SQLite e uso de `@model_validator(mode='after')` no Pydantic v2 (`src/regras.py` e `src/app.py`) |
| 4 | https://share.gemini.google/xIi8ymR2jAlH | Continuação da consulta sobre assinatura `HMAC-SHA256` em bytes brutos com `hmac.compare_digest` e worker de Outbox com backoff exponencial, jitter e teto em `Retry-After` fora de transação aberta (`src/integracoes.py` e `docs/pesquisa.md` P08, P10) |
| 5 | https://share.gemini.google/zpPcpf36SUKu | Continuação da consulta sobre cache de `requirements.txt`, permissões de usuário não-root na pasta `/data` para arquivos `-wal`/`-shm` do SQLite e `HEALTHCHECK` nativo com `urllib.request` (`Containerfile` e `docs/pesquisa.md` P13) |

*(Se nenhuma IA foi utilizada, escreva: **"Nenhuma IA utilizada."**)*

## 3. Compromisso

Declaro que todo o conteúdo deste repositório que não é de minha autoria direta
está declarado acima, e que consigo explicar qualquer trecho entregue — tenha
ele vindo da minha cabeça, de um site ou de uma IA consultada.

**Nome / RA:** Felipe Broetto Araujo — 23167564-2

[^transparencia]: Este arquivo é, ele mesmo, um exemplo de markdown bem
    usado: *alert* para a regra crítica, tabelas para os registros e *footnote*
    para justificativas. O mesmo padrão vale para os `.md` que você entregar.
[^plagio]: Rubrica comum da disciplina: conteúdo de LLM não declarado
    configura plágio e zera a prova — o link público da conversa é o que
    transforma "copiou" em "consultou".