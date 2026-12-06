# Conecta Comunidade — trabalho de Tecnologias Emergentes

API de parceiros, projetos e atividades voluntárias (Python 3.12, FastAPI, SQLite), com servidor MCP,
assistente de análise de risco, rota de horas por voluntário e um fluxo no Dify. Branch do trabalho:
`trabalho-te`, criada de `1746ad4`.

Variante (`variante/te.json`): porta **8137** no host, até **4** voluntários na lista, US$ 0,30 por milhão de
tokens de entrada, US$ 2,40 de saída e 1.800 execuções por mês.

## Os 8 comandos de conferência

Precisa de Docker com Compose. Nenhuma chave é necessária.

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

- `python conferir.py` (na raiz, com a porta 8137 livre) roda a conferência de formato do enunciado.
- `popular.py` imprime o id do projeto criado (`1` num volume vazio; `docker compose down -v` apaga o volume).
- `mcp` lê uma mensagem JSON-RPC por linha da entrada padrão e encerra no fim dela.
- Depois do build, tudo roda sem internet com o provedor `simulado`.
- Depois de editar o código, reconstrua: `docker compose --profile "*" build`.

## Serviços

| Serviço | Sobe com `up` | O que faz |
| --- | --- | --- |
| `api` | sim | API em `http://localhost:8137`, banco no volume `dados` |
| `mocks` | sim | ViaCEP e receptor de webhook simulados |
| `testes` | não | Suíte e scripts, com banco próprio em `/tmp` |
| `mcp` | não | Servidor MCP em stdio |
| `assistente` | não | Análise de risco de um projeto (recebe o id) |

O webhook é entregue sob demanda: `docker compose exec api python -m src.integracoes`.

## Assistente

`docker compose run --rm assistente <id>` imprime em stdout somente o JSON
(`projeto_id`, `resumo`, `risco`, `justificativa`); tokens e custo vão para stderr.

| Variável | Padrão | Para quê |
| --- | --- | --- |
| `ASSISTENTE_PROVEDOR` | `simulado` | `simulado` (determinístico, sem rede) ou `gemini` |
| `GEMINI_API_KEY` | vazio | Só para o `gemini`; coloque no `.env`, que o Git ignora |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Opcional |

Para usar o `gemini`, copie `.env.example` para `.env`, preencha a chave e defina
`ASSISTENTE_PROVEDOR=gemini`. O provedor `gemini` tem testes com respostas simuladas; não foi exercitado
contra a API real.

## Servidor MCP

Ferramentas: `consultar_parceiro`, `relatorio_projeto` (leitura) e `registrar_atividade` (escrita).
Configuração para o harness em `.mcp.json` e `.agents/mcp_config.json`. Antes de ligar um agente a ele, leia
[`docs/seguranca.md`](docs/seguranca.md).

## Horas por voluntário

`GET /projetos/{id}/voluntarios`: atividades concluídas por voluntário, ordenadas por horas realizadas.
Regras em [`docs/voluntarios/spec.md`](docs/voluntarios/spec.md). Agentes usados: `.claude/agents/spec.md`,
`tester.md` e `coder.md` (`auditor-te.md` é o revisor somente leitura).

## API

Contrato em [`docs/openapi.yaml`](docs/openapi.yaml). Parâmetros anteriores em `variante/params.json`
(paginação de 10, até 8 horas por atividade, 3 tentativas de webhook). Exemplo (PowerShell):

```powershell
Invoke-RestMethod http://localhost:8137/projetos/1/relatorio
```

## Onde está cada item

| Item | Entrega |
| --- | --- |
| A — Build reproduzível | `Dockerfile`, `requirements.in`, [`ADR-06`](docs/adr/ADR-06-build-reproduzivel.md) |
| B — Compose | `compose.yaml`, `scripts/popular.py` |
| C — MCP | `src/mcp/`, `tests/mcp/`, [`ADR-07`](docs/adr/ADR-07-servidor-mcp.md) |
| D — Assistente | `src/assistente/`, `tests/assistente/`, [`ADR-08`](docs/adr/ADR-08-assistente.md) |
| E — Injeção indireta | `src/assistente/guardas.py`, [`docs/seguranca.md`](docs/seguranca.md) |
| F — Contexto e custo | `AGENTS.md`, `.agents/skills/`, `scripts/contar_tokens.py`, [`docs/custo.md`](docs/custo.md) |
| G — Voluntários | `docs/voluntarios/`, `.claude/agents/`, `tests/app/test_voluntarios.py` |
| H — Dify | `dify/ceps.yml` (abaixo) |

`docs/te/` (requisitos e progresso) e `docs/openapi.yaml` também foram escritos ou atualizados neste trabalho.
Os demais documentos em `docs/` e `evidencias/`, e o `Containerfile`, são da avaliação anterior.
Uso de IA e fontes: [`FONTES.md`](FONTES.md).

## Limitações conhecidas

- A API não tem autenticação.
- O servidor MCP processa uma requisição por vez (ADR-07).
- Um id numérico grande demais nas rotas de projeto devolve `500` em vez de `404`.

## Fluxo no Dify (consulta de CEPs)

DSL em [`dify/ceps.yml`](dify/ceps.yml), app do tipo Workflow. No Dify: **Criar → Importar App**.
Consulta no máximo 5 CEPs por execução, os primeiros do texto.

Entrada de teste (três CEPs existentes e um inexistente):

```
Entregas: 01001000, 20040002 e 30130010; tambem 99999999.
```

Esperado: tabela em Markdown com as três primeiras linhas preenchidas e `99999999` como "não encontrado".
Um texto sem sequência de exatamente 8 dígitos devolve o aviso de que nenhum CEP foi encontrado.
