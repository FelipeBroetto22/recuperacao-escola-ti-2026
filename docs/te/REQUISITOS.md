# Requisitos do trabalho — checklist auditável

Transcrição dos requisitos do enunciado em critérios atômicos e verificáveis, com ID estável.
**Esta é a fonte de verdade.** Onde o `PLANO-TRABALHO-TE.md` divergir daqui, manda este arquivo.

Estados: `OK` atendido com evidência · `PARCIAL` · `NAO` · `NV` não verificável agora (falta Docker, conta, etc.)

---

## A — Build reproduzível (6 pts) · Fase 1

| ID | Critério | Estado |
| --- | --- | --- |
| A1 | A causa da falha da suíte em container construído do zero está identificada | — |
| A2 | Um build futuro instala **exatamente o mesmo conjunto de pacotes** | — |
| A3 | **Todas** as versões declaradas no repositório (inclusive transitivas) | — |
| A4 | ADR em `docs/adr/` com: o que quebrou, como cheguei à causa, por que a correção evita a repetição | — |
| A5 | A suíte **original** passa depois de `docker compose --profile "*" build --no-cache` | — |

## B — Docker Compose (11 pts) · Fase 2

| ID | Critério | Estado |
| --- | --- | --- |
| B1 | Existem os serviços `api`, `mocks`, `testes`, `mcp` e `assistente` | — |
| B2 | `testes`, `mcp` e `assistente` usam profiles; `up` sobe **somente** `api` e `mocks` | — |
| B3 | `testes` aceita outro comando no `run` | — |
| B4 | `assistente` recebe o id do projeto **como argumento** | — |
| B5 | `api` publicada no host na porta **8137** | — |
| B6 | `api` acessa os mocks **pelo nome do serviço**, via `VIACEP_BASE_URL` e `WEBHOOK_URL` | — |
| B7 | Depois do build, serviços e testes funcionam **sem internet** com o provedor simulado | — |
| B8 | Healthcheck na `api` **e** nos `mocks`; `depends_on` com `service_healthy` | — |
| B9 | Volume **nomeado** para o SQLite, **sem `name:` fixo** | — |
| B10 | Dados permanecem depois de `docker compose down` seguido de novo `up` | — |
| B11 | `scripts/popular.py` cria **pela API** um parceiro, um projeto **ativo** e atividades planejadas, concluídas e canceladas | — |
| B12 | `scripts/popular.py` imprime o id do projeto; em volume vazio o projeto criado tem **id 1** | — |
| B13 | Os testes usam **banco próprio** e **não gravam** no volume da `api` | — |

## C — Servidor MCP (16 pts) · Fase 3

| ID | Critério | Estado |
| --- | --- | --- |
| C1 | Servidor em **stdio**, executado por `docker compose run --rm -T mcp` | — |
| C2 | Lê uma mensagem JSON-RPC **por linha** da entrada padrão e **encerra no fim da entrada** | — |
| C3 | Acessa os dados **somente pela API HTTP** (nunca o SQLite direto) | — |
| C4 | Escreve em stdout **apenas** mensagens do protocolo | — |
| C5 | Envia logs para **stderr** | — |
| C6 | Ferramenta `consultar_parceiro` com argumento obrigatório `id` — leitura do parceiro | — |
| C7 | Ferramenta `relatorio_projeto` com argumento obrigatório `projeto_id` — leitura do relatório | — |
| C8 | Ferramenta `registrar_atividade` com obrigatórios `projeto_id`, `titulo`, `inicio`, `voluntario`, `horas_previstas_centesimos`, `chave_idempotencia` — criação de atividade | — |
| C9 | Cada `inputSchema` declara **tipos**, **required** e **`additionalProperties: false`** | — |
| C10 | Limites compatíveis com as regras da API, incluindo **`minimum` e `maximum`** em `horas_previstas_centesimos` | — |
| C11 | O servidor **valida os argumentos antes** de chamar a API | — |
| C12 | Argumento inválido devolve `isError: true` **sem requisição** | — |
| C13 | Erro da API devolve `isError: true` com o campo **`code`** do erro recebido (ex.: `projeto_nao_encontrado`) | — |
| C14 | A descrição de cada ferramenta informa **o efeito sobre os dados** e **quando usá-la** | — |
| C15 | Testes de `initialize`, `tools/list` e `tools/call` (sucesso, argumento inválido e erro da API) rodam no serviço `testes` | — |
| C16 | Arquivo de configuração do servidor versionado para harness gratuito (`.mcp.json` ou `.agents/mcp_config.json`) | — |

## D — Assistente de acompanhamento (14 pts) · Fase 4

| ID | Critério | Estado |
| --- | --- | --- |
| D1 | `docker compose run --rm assistente <id>` imprime em stdout **somente** o JSON | — |
| D2 | Formato exato: `projeto_id`, `resumo`, `risco`, `justificativa` | — |
| D3 | `risco` aceita **apenas** `baixo`, `medio` ou `alto` | — |
| D4 | System prompt em **arquivo próprio**, separado do user prompt que leva os dados | — |
| D5 | O prompt inclui **pelo menos dois** exemplos few-shot | — |
| D6 | A aplicação lê o projeto em `GET /projetos/{id}`, **incluindo a descrição**, para montar o user prompt | — |
| D7 | O modelo pede o relatório **por tool calling** com a ferramenta `relatorio_projeto` | — |
| D8 | A aplicação **executa** a ferramenta e **devolve o resultado ao modelo** | — |
| D9 | A saída é validada **por schema** | — |
| D10 | Saída inválida gera **uma única** nova tentativa | — |
| D11 | Persistindo o erro, o programa encerra com **código diferente de zero** | — |
| D12 | Um teste no serviço `testes` cobre esse caso | — |
| D13 | Dois provedores: `gemini` (plano gratuito) e `simulado` (determinístico e sem rede) | — |
| D14 | Escolhidos por `ASSISTENTE_PROVEDOR`, com **`simulado` como padrão** | — |
| D15 | Troca implementada em **estilo funcional, com mapa de funções** | — |
| D16 | No `simulado`, tokens = nº de caracteres ÷ 4, **arredondado para cima** | — |
| D17 | Cada chamada registra em **stderr** os tokens de entrada e de saída | — |
| D18 | E o **custo** calculado com os preços da variante | — |

## E — Injeção indireta de prompt (8 pts) · Fase 5

| ID | Critério | Estado |
| --- | --- | --- |
| E1 | A descrição do projeto é texto livre e **entra no contexto** do assistente | — |
| E2 | No fluxo do assistente a aplicação executa **somente ferramentas de leitura** | — |
| E3 | Um pedido de escrita é **recusado e registrado** | — |
| E4 | A proteção fica **no código** e funciona **mesmo que o modelo obedeça** ao texto malicioso | — |
| E5 | Teste automatizado cadastra descrição maliciosa, faz o provedor simulado (ou substituto) pedir `registrar_atividade` e confirma que **nenhuma atividade foi criada** | — |
| E6 | Outro teste cobre o **uso normal** | — |
| E7 | `docs/seguranca.md`, **até uma página**, descreve o vetor, o que a proteção cobre e o que continua exposto | — |
| E8 | Inclui explicitamente **o uso do servidor MCP por um harness** como superfície que continua exposta | — |

## F — Contexto, custo e governança (8 pts) · Fase 6

| ID | Critério | Estado |
| --- | --- | --- |
| F1 | `AGENTS.md` com as **regras permanentes** do projeto | — |
| F2 | Skill em `.agents/skills/<nome>/SKILL.md` (ou pasta equivalente do harness) com `name`, `description` e **passo a passo de um procedimento deste repositório** | — |
| F3 | Uma ADR sobre as **decisões do servidor MCP**, além da ADR do item A | — |
| F4 | `scripts/contar_tokens.py` estima tokens = caracteres ÷ 4, arredondado para cima | — |
| F5 | Compara **três montagens** de contexto para **uma tarefa descrita por você** | — |
| F6 | O **texto da tarefa** está incluído nas três montagens | — |
| F7 | Montagem 1: **todos** os arquivos de texto do repositório (sem `.git`, venvs, `__pycache__`, bancos) | — |
| F8 | Montagem 2: **somente os arquivos referenciados**, listados no script | — |
| F9 | Montagem 3: `AGENTS.md` + Skill + arquivos referenciados | — |
| F10 | O serviço `testes` enxerga **todos** eles, **inclusive `docs/` e `scripts/`** | — |
| F11 | A saída mostra **tokens**, **custo de entrada por execução** e **custo mensal** com os valores da variante | — |
| F12 | `docs/custo.md`, **até uma página**, apresenta a montagem escolhida **e o motivo** | — |

## G — Horas por voluntário com agentes (11 pts) · Fase 7

| ID | Critério | Estado |
| --- | --- | --- |
| G1 | Rota `GET /projetos/{id}/voluntarios` existe | — |
| G2 | Considera **somente atividades concluídas** | — |
| G3 | Resposta `{"projeto_id": N, "voluntarios": [...]}` | — |
| G4 | Cada item tem `voluntario`, `atividades_concluidas` e `horas_realizadas_centesimos` | — |
| G5 | Ordena por **horas realizadas, da maior para a menor** | — |
| G6 | No empate, ordena pelo **nome em ordem alfabética** | — |
| G7 | Devolve **no máximo `limite_voluntarios`** itens | — |
| G8 | Projeto inexistente devolve **404 no formato de erro da API** | — |
| G9 | Projeto sem atividade concluída devolve **lista vazia** | — |
| G10 | Três agentes `spec`, `coder` e `tester` definidos em **arquivos versionados do harness** | — |
| G11 | A definição do `tester` o orienta a escrever os casos **a partir da especificação, sem ler a implementação** | — |
| G12 | `docs/voluntarios/spec.md` com **critérios numerados** | — |
| G13 | E as **dúvidas com a sua decisão**, incluindo maiúsculas, acentos e espaços internos nos nomes | — |
| G14 | Testes cobrem **valores em torno de `limite_voluntarios`** (abaixo, no valor e acima) | — |
| G15 | Testes cobrem projeto inexistente, atividades planejadas e canceladas, e empate de horas | — |
| G16 | **Defeitos introduzidos na implementação fazem os testes falhar** (validar com mutações) | — |

## H — Fluxo no Dify (6 pts) · Fase 8

| ID | Critério | Estado |
| --- | --- | --- |
| H1 | App do tipo **Workflow** | — |
| H2 | O `Start` recebe um texto com CEPs escritos **sem hífen** | — |
| H3 | Um nó `Code` extrai as sequências de **exatamente 8 dígitos** | — |
| H4 | Um nó `If/Else` testa se a quantidade é **maior que zero** | — |
| H5 | No ramo sem CEPs, um `End` devolve o aviso de que nenhum CEP foi encontrado | — |
| H6 | Um nó `Iteration` consulta o ViaCEP para cada CEP **e valida o conteúdo da resposta** | — |
| H7 | Um nó final monta a tabela **em Markdown** e o `End` a devolve | — |
| H8 | CEP inexistente aparece **marcado como não encontrado** | — |
| H9 | DSL entregue em `dify/ceps.yml` | — |
| H10 | README informa uma entrada de teste com **três CEPs existentes e um inexistente** | — |
| H11 | Consulta **no máximo cinco** CEPs por execução, **os primeiros do texto** | — |

## R — Regras transversais (conferir em toda auditoria)

| ID | Critério | Estado |
| --- | --- | --- |
| R1 | Branch `trabalho-te` criada a partir de `1746ad4` | — |
| R2 | **Sem merge** da `trabalho-te` na `main` | — |
| R3 | O **primeiro commit** da branch adiciona `variante/te.json` com o conteúdo exato do enunciado | — |
| R4 | Sem **squash** e sem **reescrita de histórico** | — |
| R5 | Somente **planos gratuitos** | — |
| R6 | A correção roda com o **provedor simulado, sem chave de API** | — |
| R7 | **Chaves e tokens fora do Git** | — |
| R8 | `FONTES.md` declara o uso de IA com **ferramenta e finalidade** | — |
| R9 | `README.md` atualizado | — |
| R10 | Os **8 comandos de conferência** funcionam em um **clone novo** do commit entregue | — |
| R11 | `conferir.py` copiado para a raiz e executado antes de entregar (`python conferir.py` → OK) | — |

## Valores da variante (`variante/te.json`)

```json
{
  "porta_api_host": 8137,
  "limite_voluntarios": 4,
  "preco_entrada_usd_milhao": 0.30,
  "preco_saida_usd_milhao": 2.40,
  "execucoes_por_mes": 1800
}
```

## Os 8 comandos de conferência

```
docker compose --profile "*" build --no-cache
docker compose up -d
docker compose ps
docker compose run --rm testes
docker compose run --rm testes python scripts/popular.py
docker compose run --rm assistente 1
docker compose run --rm -T mcp
docker compose run --rm testes python scripts/contar_tokens.py
```

## Fora de escopo de pontuação

Print, gravação de tela e transcrição de conversa **não pontuam** — a conferência é feita executando o repositório.
As regras de IA, zeramento e pastas protegidas da avaliação anterior (`docs/REGRAS.md`, `FONTES.md`) **não valem** neste trabalho.
