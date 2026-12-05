# Especificação — horas por voluntário (`GET /projetos/{id}/voluntarios`)

Consolida, para um projeto, as atividades concluídas e as horas realizadas de cada voluntário. É uma rota de
leitura: não exige `Idempotency-Key` e não altera dados. A rota também deve constar em `docs/openapi.yaml`.

`limite_voluntarios` é o valor definido em `variante/te.json` (nesta variante, `4`).

## Contrato

### Sucesso: `200`, `application/json`

```json
{
  "projeto_id": 7,
  "voluntarios": [
    { "voluntario": "Bruno Lima", "atividades_concluidas": 2, "horas_realizadas_centesimos": 600 },
    { "voluntario": "Ângela Souza", "atividades_concluidas": 1, "horas_realizadas_centesimos": 250 },
    { "voluntario": "Zuleica Reis", "atividades_concluidas": 1, "horas_realizadas_centesimos": 250 }
  ]
}
```

| Campo | Tipo | Significado |
| --- | --- | --- |
| `projeto_id` | inteiro | `id` do projeto consultado |
| `voluntarios` | lista | um item por voluntário; pode ser vazia |
| `voluntarios[].voluntario` | texto | grafia exibida (C8 e C9) |
| `voluntarios[].atividades_concluidas` | inteiro | quantidade de atividades concluídas do voluntário no projeto |
| `voluntarios[].horas_realizadas_centesimos` | inteiro | soma das horas realizadas dessas atividades (`100` = 1h) |

### Projeto inexistente: `404`, `application/problem+json`

Campos `type`, `title`, `status`, `detail`, `instance`, `code` e `correlation_id`, com `status` igual a `404`
e `code` igual a `projeto_nao_encontrado`.

## Chave do nome

Dois nomes são do **mesmo voluntário** quando têm a mesma chave, obtida do campo `voluntario` assim:

1. remover os espaços das pontas;
2. contar cada sequência de espaços internos como um único espaço;
3. ignorar acentos e demais sinais diacríticos (`Â` = `A`, `ç` = `c`);
4. ignorar maiúsculas e minúsculas.

A chave serve apenas para agrupar e ordenar; ela nunca aparece na resposta.

## Critérios

### Resposta

- **C1** — Para um projeto existente, a rota responde `200` com `Content-Type: application/json` e um objeto com
  exatamente as chaves `projeto_id` e `voluntarios`; `projeto_id` é o `id` consultado.
- **C2** — Cada item de `voluntarios` tem exatamente as chaves `voluntario`, `atividades_concluidas` e
  `horas_realizadas_centesimos`; as duas últimas são inteiros (nunca texto nem número com casa decimal).

### O que entra na conta

- **C3** — Para cada voluntário, `atividades_concluidas` é o número de atividades dele com status `concluida` no
  projeto, e `horas_realizadas_centesimos` é a soma das horas realizadas delas, não das previstas.
- **C4** — Atividades `planejada` e `cancelada` não alteram `atividades_concluidas` nem
  `horas_realizadas_centesimos`. Quem só tem atividades nesses status não aparece na lista.
- **C5** — Atividades de outros projetos não entram, mesmo que o nome do voluntário seja o mesmo.

### Agrupamento e grafia

- **C6** — Nomes que diferem só em maiúsculas/minúsculas (`Maria Silva`, `MARIA SILVA`), só em acentos
  (`João`, `Joao`) ou nos dois ao mesmo tempo formam um único item, com contagem e horas somadas.
- **C7** — Nomes que diferem só em espaços nas pontas ou na quantidade de espaços entre palavras
  (`Ana Paula`, `  Ana   Paula  `) formam um único item. A presença ou ausência de espaço continua
  diferenciando: `Ana Paula` e `Anapaula` são dois itens.
- **C8** — `voluntario` traz a **primeira grafia cadastrada**: o nome registrado na atividade de menor `id`
  entre as atividades `concluida` daquele voluntário no projeto. A ordem em que as atividades foram
  concluídas, o campo `inicio` e atividades `planejada` ou `cancelada` (mesmo com `id` menor) não mudam a escolha.
- **C9** — A grafia exibida mantém maiúsculas, minúsculas e acentos da atividade escolhida em C8, sem espaços
  nas pontas e com um único espaço entre palavras. Exemplo: `"  ângela   SOUZA "` é exibido como
  `"ângela SOUZA"`.

### Ordenação e limite

- **C10** — Os itens vêm ordenados por `horas_realizadas_centesimos`, da maior para a menor, independentemente
  da quantidade de atividades, do nome e da ordem de cadastro.
- **C11** — Com horas iguais, os itens vêm em ordem alfabética crescente da chave do nome. Exemplos:
  `Ângela` vem antes de `Zuleica`; `bruno` vem antes de `Carla`.
- **C12** — Com menos voluntários distintos (com atividade concluída) que `limite_voluntarios`, ou exatamente
  essa quantidade, todos aparecem (nesta variante: 3 voluntários dão 3 itens; 4 dão 4).
- **C13** — Com mais voluntários que `limite_voluntarios`, a lista tem exatamente `limite_voluntarios` itens:
  os primeiros da ordenação de C10 e C11 (nesta variante: com 5, o quinto fica de fora). Isso vale também
  quando o empate de horas cai no ponto de corte.
- **C14** — O limite conta voluntários já agrupados e é aplicado depois da soma e da ordenação: várias grafias
  do mesmo nome ocupam uma só posição, e as horas de todas as atividades concluídas dele contam.

### Casos sem dados e erro

- **C15** — Projeto existente sem nenhuma atividade responde `200` com `"voluntarios": []`.
- **C16** — Projeto existente que só tem atividades `planejada` e/ou `cancelada` responde `200` com
  `"voluntarios": []`.
- **C17** — `id` de projeto inexistente responde `404` com `Content-Type: application/problem+json`, os campos do
  contrato de erro, `status` `404` e `code` `projeto_nao_encontrado`.
- **C18** — As respostas `200` e `404` da rota trazem o header `X-Correlation-ID`; no `404`, o valor é igual ao
  campo `correlation_id`.

### Parâmetro inválido

- **C19** — `id` que não é um inteiro maior ou igual a 1 (`0`, `-1`, `abc`) responde `400` com `code`
  `parametro_invalido`, como as demais rotas de projeto.

## Dúvidas e decisões

"Decidido" é decisão de quem pediu; "Proposta" foi acrescentada nesta especificação e pode ser revista.

| # | Dúvida | Decisão | Motivo | Origem | Critérios |
| --- | --- | --- | --- | --- | --- |
| D1 | Maiúsculas e minúsculas diferenciam voluntários? | Não: agrupar ignorando caixa e exibir a primeira grafia cadastrada | O nome é texto livre; a caixa varia na digitação | Decidido | C6, C8 |
| D2 | Acentos diferenciam voluntários? | Não: ignorados só na chave de agrupamento e de ordenação; a grafia exibida é a original | Acento omitido na digitação não deve dividir as horas | Decidido | C6, C9, C11 |
| D3 | Como tratar espaços nas pontas e internos? | Na chave, pontas removidas e sequências internas contam como um só | Espaço sobrando é erro de digitação | Decidido | C7 |
| D4 | O que é "ordem alfabética" no empate? | Ordem pela chave normalizada | Pela ordem dos códigos dos caracteres, `Ângela` iria depois de `Zuleica` | Decidido | C11 |
| D5 | Planejadas e canceladas entram? | Não, nem na contagem | O pedido considera somente atividades concluídas | Decidido | C4 |
| D6 | Projeto sem concluídas e projeto inexistente | `200` com lista vazia; `404` com `code` `projeto_nao_encontrado` | Ausência de dados não é erro; segue o contrato de erro da API | Decidido | C15, C16, C17 |
| D7 | Como saber qual grafia é a "primeira cadastrada"? | A da atividade de menor `id` (ordem de criação), não a da primeira concluída nem a de `inicio` mais antigo | O `id` é visível pela API e não muda | Proposta | C8 |
| D8 | Atividades não concluídas contam para escolher a grafia? | Não: só as concluídas do próprio projeto | Atividades fora do cálculo não influenciam a resposta; cancelar uma não altera o nome exibido | Proposta | C8 |
| D9 | E se o nome de uma atividade foi editado enquanto planejada? | Vale o nome atual da atividade | É o único que a API expõe | Proposta | C8 |
| D10 | A grafia exibida mantém os espaços sobrando? | Não: pontas removidas e um único espaço entre palavras | A mesma pessoa não deve aparecer com espaçamento acidental | Proposta | C9 |
| D11 | Tabulação, quebra de linha e espaço não separável são espaços? | Sim, qualquer espaço em branco Unicode segue as regras de D3 e D10 | São invisíveis ou parecidos com espaço, comuns em texto colado | Proposta | C7, C9 |
| D12 | Nomes parecidos (abreviação, sobrenome faltando, hífen, apóstrofo) são a mesma pessoa? | Não: só caixa, acentos e espaços são ignorados | Juntar por semelhança pode somar horas de pessoas diferentes | Proposta | C7 |
| D13 | Dois homônimos reais são separados? | Não: a atividade só guarda o nome, então contam como um | A API não tem identificador de voluntário | Proposta | C6 |
| D14 | Empate no ponto de corte aumenta a lista? | Não: o limite é rígido; a ordem alfabética decide quem fica | O pedido diz "no máximo" | Proposta | C13 |
| D15 | O status do projeto muda a resposta? | Não: `rascunho`, `ativo` e `encerrado` respondem do mesmo modo | O pedido não restringe, e o relatório do projeto é leitura | Proposta | C1, C3 |
| D16 | A resposta informa quantos voluntários ficaram de fora, ou tem paginação? | Não: só `projeto_id` e `voluntarios` | É o formato pedido | Proposta | C1, C13 |
| D17 | O que responder para `id` inválido? | `400` `parametro_invalido` | Mesmo comportamento das outras rotas; levantada pelo agente `tester` | Proposta | C19 |
| D18 | A grafia exibida em forma Unicode decomposta é convertida? | Não: os caracteres saem como foram cadastrados | Só a chave é normalizada | Proposta | C9 |

## Verificação por mutação (05/12/2026)

Um defeito por vez foi introduzido numa cópia descartável do código e `tests/app/test_voluntarios.py` (76 casos)
foi executado. Os 12 defeitos foram detectados:

| Defeito introduzido | Testes que falharam |
| --- | ---: |
| Ordem crescente de horas | 16 |
| Sem limite | 6 |
| Limite menor em um | 9 |
| Limite maior em um | 6 |
| Planejadas e canceladas entrando | 7 |
| Desempate pelo nome exibido | 11 |
| Última grafia no lugar da primeira | 14 |
| Acentos diferenciando | 8 |
| Caixa diferenciando | 17 |
| Espaços internos diferenciando | 12 |
| Limite aplicado antes de agrupar | 8 |
| `200` para projeto inexistente | 3 |
