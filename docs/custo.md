# Custo de contexto

## Tarefa medida
Adicionar `GET /projetos/{id}/voluntarios` (horas por voluntário). O texto completo está em
`scripts/contar_tokens.py` e entra nas três montagens.

## Medição
`docker compose run --rm testes python scripts/contar_tokens.py` — tokens = caracteres ÷ 4, arredondado para
cima; preço de entrada US$ 0,30 por milhão e 1.800 execuções por mês (`variante/te.json`).

| Montagem | Tokens | US$ por execução | US$ por mês |
| --- | ---: | ---: | ---: |
| 1. Todos os arquivos de texto | 177.465 | 0,053240 | 95,83 |
| 2. Somente os referenciados | 21.394 | 0,006418 | 11,55 |
| 3. `AGENTS.md` + Skill + referenciados | 22.324 | 0,006697 | 12,05 |

Medido em 05/12/2026, num clone limpo, já com a rota implementada. Os valores mudam quando os arquivos mudam; o script é a fonte atual. São só os
tokens de **entrada**: saída, novas tentativas e leituras extras do agente não estão na conta.

Referenciados: `src/app.py`, `src/regras.py`, `tests/app/test_atividades.py`, `docs/openapi.yaml`,
`variante/te.json`.

## Escolha: montagem 3

- Custa **US$ 0,50 por mês a mais** que a montagem 2 (menos de 5%) e leva junto o que não está nos
  referenciados: como rodar os testes, a regra de escrever o teste antes, o que não pode ir para log e o
  passo a passo de uma rota de leitura. Também declara como regra o que no código só aparece como exemplo.
- Sem isso, o risco é precisar refazer a execução, e uma única repetição custa o mesmo que essa diferença
  somada em cerca de 24 execuções. **O ganho de qualidade é uma expectativa minha, não foi medido.**
- Custa cerca de **oito vezes menos** que a montagem 1, que ainda inclui material sem relação com a tarefa
  (enunciado, pesquisa, evidências, lock de dependências), ruído que disputa a atenção do modelo.

## Quando rever
Se a tarefa tocar outras partes (webhook, integrações, MCP), a lista de referenciados precisa mudar: uma
montagem pequena e errada custa menos e entrega pior.
