# ADR-07 — Servidor MCP em stdio com o SDK oficial e uma requisição por vez

Status: Aceito

## Contexto

O item C pede um servidor MCP em stdio, executado por `docker compose run --rm -T mcp`, que lê uma mensagem
JSON-RPC por linha, **encerra no fim da entrada**, escreve em stdout só o protocolo e acessa os dados apenas
pela API HTTP.

Testei o SDK oficial (`mcp==2.3.0`) entregando as mensagens por um pipe. Quando a entrada acaba, o SDK cancela
o que ainda está em andamento: uma ferramenta que demorava 0,5 s recebeu
`{"id":4,"error":{"code":-32000,"message":"Connection closed"}}` no lugar do resultado. O processo saiu com
código 0, ou seja, a perda é silenciosa. Além disso, o SDK despacha requisições em paralelo, então um
`relatorio_projeto` escrito depois de um `registrar_atividade` podia ser executado antes dele.

## Alternativas consideradas

1. **SDK puro.** Menos código, mas perde respostas no uso por pipe.
2. **Loop JSON-RPC escrito à mão.** Controle total, mas eu passaria a ser responsável por negociação de versão,
   formatos de erro e tipos do protocolo.
3. **SDK mais uma camada entre o transporte e o servidor**, que entrega uma requisição por vez.

## Decisão

Alternativa 3. `src/mcp/servidor.py:servir` repassa as mensagens e, depois de uma requisição, só lê a próxima
linha quando a resposta com o mesmo `id` foi enviada.

- `src/mcp/ferramentas.py`: um único `inputSchema` por ferramenta, usado para anunciar (`tools/list`) e para
  validar antes de qualquer requisição (`jsonschema`, agora dependência direta). Inteiro com casa decimal
  (`1.0`) e data sem fuso são conferidos à parte.
- `src/mcp/cliente_api.py`: único acesso aos dados, por HTTP em `API_BASE_URL`.
- Falhas de ferramenta voltam como `isError: true` com um `code` (o da API, ou `argumentos_invalidos`,
  `ferramenta_desconhecida`, `api_indisponivel`).
- Configuração versionada: `.mcp.json` e `.agents/mcp_config.json`.

## Consequências

**Positivas.**
- Todas as respostas saem antes de o processo encerrar, e a ordem de execução é a ordem escrita.
- O protocolo continua sendo o da implementação de referência.

**Negativas.**
- Não há paralelismo: uma chamada lenta segura as seguintes (o limite é o timeout HTTP de 10 s).
- Pelo mesmo motivo, um `notifications/cancelled` só é lido depois que a chamada termina.
- A camada depende dos tipos de mensagem do SDK; uma atualização do `mcp` exige rodar `tests/mcp` de novo.
