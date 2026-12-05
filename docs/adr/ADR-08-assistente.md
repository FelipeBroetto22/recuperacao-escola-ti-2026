# ADR-08 — Assistente com laço próprio de tool calling e provedores como funções

Status: Aceito

## Contexto

O item D pede um comando (`docker compose run --rm assistente <id>`) que analise o risco de um projeto,
com o modelo pedindo o relatório por tool calling, saída validada por schema, uma única nova tentativa e
dois provedores (`gemini` e `simulado`) escolhidos por `ASSISTENTE_PROVEDOR`.

## Alternativas consideradas

1. **Framework de agentes ou SDK do fornecedor.** Menos código de integração, mas mais dependências no lock
   e o laço, que é o que precisa ser controlado e explicado, ficaria escondido.
2. **Classes com herança, uma por provedor.** O enunciado pede estilo funcional com mapa de funções.
3. **Laço próprio, provedores como funções e HTTP direto com `httpx`.**

## Decisão

Alternativa 3.

- `src/assistente/provedores.py`: `PROVEDORES = {"simulado": ..., "gemini": ...}`; as duas funções têm a
  mesma assinatura e usam um formato neutro de mensagens.
- `src/assistente/agente.py`: lê `GET /projetos/{id}`, oferece ao modelo só `relatorio_projeto` (com o mesmo
  contrato do servidor MCP), executa a ferramenta e devolve o resultado.
- `src/assistente/prompts/system.md`: system prompt com três exemplos; os dados vão no user prompt.
- `src/assistente/esquema.py`: `jsonschema`, com `projeto_id` fixado no id pedido.
- Resposta sem o relatório ter sido obtido é tratada como inválida.
- No `simulado`, tokens = caracteres ÷ 4 arredondados para cima, e o risco segue uma regra fixa.
- Preços lidos de `variante/te.json`; tokens e custo por chamada em stderr.
- O modelo padrão do `gemini` é `gemini-3.5-flash-lite`, trocável por `GEMINI_MODEL`.

## Consequências

**Positivas.** Funciona sem rede e sem chave; o laço é curto e testável com um provedor substituto.

**Negativas.**
- O formato do Gemini é mantido à mão; se a API mudar, é aqui que quebra.
- O provedor `gemini` só tem teste com respostas simuladas: ele **não foi exercitado contra a API real**.
- A classificação do `simulado` é uma regra fixa, não uma análise de modelo.
