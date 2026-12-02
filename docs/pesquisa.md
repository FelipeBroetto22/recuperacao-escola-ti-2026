# Pesquisa Aplicada

## P01 — SDD e rastreabilidade

Como não esquecer nenhuma regra de negócio na hora de programar e testar a API (são 3 recursos e 22 regras no enunciado).
- Contexto na prova: muitos requisitos cruzados entre parceiros, projetos, atividades, CEP e webhook que precisavam virar testes verificáveis.
- Fontes (2026-11-25): https://github.com/github/spec-kit e https://martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html
- Aprendizado: o Spec Kit divide o projeto em `constitution`, `spec`, `plan` e `tasks` antes do código, enquanto o artigo no site do Martin Fowler mostra que a especificação perde valor se ficar abandonada depois da primeira entrega.
- Decisão: usar códigos curtos (`RF-xx`, `RNF-xx`, `RN-xx`, `CT-xx`) já em [docs/tasks.md](tasks.md), [docs/spec.md](spec.md) e [docs/tests.md](tests.md), descartando deixar requisitos apenas descritos em texto corrido sem código identificador.
- Limitação: a conferência desses códigos entre documentos, testes e PRs continua dependendo de revisão humana a cada entrega.

## P02 — Contract-first e OpenAPI 3.1

Qual a vantagem prática de fechar o contrato YAML antes de codificar as rotas e como o OpenAPI 3.1 trata campos nulos e variações de entrada.
- Contexto na prova: definir formatos exatos de `PUT /parceiros/{id}`, `PATCH /atividades/{id}/status` e retorno de percentual sem divergência entre documentação e código.
- Fontes (2026-11-26): https://spec.openapis.org/oas/v3.1.0.html e https://swagger.io/docs/specification/v3_0/basic-structure/
- Aprendizado: na estrutura 3.0 do Swagger usava-se `nullable: true`, enquanto a especificação OpenAPI 3.1 alinha totalmente com JSON Schema e usa `type: ["string", "null"]`, além de permitir `oneOf` para corpos diferentes na mesma rota e `string` com `pattern` quando números decimais não podem sofrer perda em `float`.
- Decisão: escrever [docs/openapi.yaml](openapi.yaml) antes do código da API usando `type: ["string", "null"]` em `complemento`, `additionalProperties: false` nos corpos de escrita (espelhado como `extra="forbid"` em [src/app.py](../src/app.py)) e `oneOf` na mudança de status da atividade, descartando gerar documentação automática só no fim sem revisão.
- Limitação: como o YAML foi escrito manualmente antes do código, qualquer ajuste de rota exige conferir os dois arquivos juntos.

## P03 — Problem Details for HTTP APIs

O que mudou da RFC 7807 para a RFC 9457 e para que serve cada campo do envelope de erro.
- Contexto na prova: padronizar todas as falhas (`400`, `404`, `409`, `422`, `500`, `503`) em `application/problem+json` com rastreamento por `correlation_id`.
- Fontes (2026-11-30): https://www.rfc-editor.org/rfc/rfc7807 e https://www.rfc-editor.org/rfc/rfc9457
- Aprendizado: a RFC 9457 substitui a RFC 7807 esclarecendo que `title` deve ser fixo por tipo de problema (não mudar a cada ocorrência), `detail` explica o caso específico daquela chamada, `instance` identifica a rota/recurso onde ocorreu e membros extras de extensão (`code`, `correlation_id`, `errors`) podem coexistir sem quebrar clientes.
- Decisão: centralizar os handlers em [src/app.py](../src/app.py) conforme [ADR-05](adr/ADR-05-formato-tratamento-erros.md), separando erros de JSON/query (`400`) dos erros de campos do body (`422` com array `errors`), descartando retornar `{"detail": "..."}` padrão do FastAPI.
- Limitação: clientes simples precisam ler `code` além do status HTTP quando um mesmo código (`409` ou `422`) representa regras diferentes.

## P04 — Semântica HTTP e idempotência

Para que serve cada código HTTP usado na API e por que `POST` exige uma chave explícita de idempotência.
- Contexto na prova: diferenciar criações síncronas (`201`), enfileiramento assíncrono (`202`), exclusão sem corpo (`204`), erros de sintaxe/query (`400`), inexistência (`404`), conflito de estado (`409`), falha semântica de campo (`422`), limite de taxa (`429`) e indisponibilidade externa (`503`).
- Fontes (2026-12-01): https://www.rfc-editor.org/rfc/rfc9110 e https://developer.mozilla.org/pt-BR/docs/Web/HTTP/Reference/Status
- Aprendizado: a RFC 9110 define `GET`, `PUT` e `DELETE` como métodos naturalmente idempotentes pelo protocolo, enquanto `POST` não tem garantia nativa contra duplicação quando a resposta se perde num timeout de rede e o cliente repete o envio.
- Decisão: devolver códigos HTTP estritos conforme cada regra em [src/app.py](../src/app.py) e exigir o cabeçalho `Idempotency-Key` nos três endpoints `POST` que criam projetos, atividades e eventos de publicação, descartando usar `200` genérico para tudo ou confiar que o cliente nunca repetirá um `POST`.
- Limitação: o cliente precisa gerar uma chave única por intenção de criação e reutilizar a mesma chave apenas quando estiver repetindo aquela mesma operação.

## P05 — Dinheiro, horas e arredondamento

Por que contas com `float` e `round()` dão diferença em horas e percentuais, e como arredondar sempre metade para cima.
- Contexto na prova: o caso `D01` e o relatório `GET /projetos/{id}/relatorio` (`RF-08`) acumulam horas e exigem percentual em duas casas decimais com regra `half-up`.
- Fontes (2026-11-29): https://docs.python.org/3.12/tutorial/floatingpoint.html e https://docs.python.org/3.12/library/decimal.html
- Aprendizado: o tutorial oficial mostra que frações decimais como `0.1` ou `2.675` não têm representação exata em binário (`2.675` vira `2.67499999999999982...`), fazendo `round(2.675, 2)` cair para `2.67`; além disso, o `round()` padrão usa *round-half-to-even* (`round(3.125, 2)` vira `3.12`). Já a documentação do módulo `decimal` mostra como operar em base 10 exata com `ROUND_HALF_UP`.
- Decisão: guardar horas na API sempre como inteiros em centésimos (`125` = 1h15) e calcular percentuais usando `Decimal` + `quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)`, rejeitando `float` e `round()`. Aplicado em [debug/casos.py](../debug/casos.py), [src/regras.py](../src/regras.py) e testado em [tests/app/test_atividades.py](../tests/app/test_atividades.py) (`CT-26`).
- Limitação: operações com `Decimal` são mais verbosas e lentas em CPU do que `float`, mas para relatórios administrativos o ganho de exatidão compensa totalmente.

## P06 — TDD e ciclo red–green–refactor

Qual a diferença real entre ver o teste falhar antes de programar e escrever todos os testes só depois do código pronto.
- Contexto na prova: necessidade de resolver os 4 casos de debugging (`D01` a `D04`) sem mascarar sintomas e conduzir os ciclos obrigatórios de TDD na API.
- Fontes (2026-11-29): https://martinfowler.com/bliki/TestDrivenDevelopment.html e https://docs.pytest.org/en/stable/how-to/assert.html
- Aprendizado: Martin Fowler destaca que a etapa *Red* testa o próprio teste (um teste que nunca falhou pode estar passando por acidente, testando a condição errada) e que pular o *Refactor* acumula código confuso; já o guia do `pytest` mostra como validar valores e exceções específicas com `assert` direto e `pytest.raises(..., match=...)`.
- Decisão: registrar primeiro o commit `test(red)` com os testes falhando antes do commit `feat(green)` / `fix(green)` e limpar duplicações no `refactor:`, rejeitando entregar código e teste juntos num único commit. Aplicado nos três ciclos em [evidencias/tdd/ciclo-01.md](../evidencias/tdd/ciclo-01.md), [ciclo-02.md](../evidencias/tdd/ciclo-02.md) e [ciclo-03.md](../evidencias/tdd/ciclo-03.md).
- Limitação: exige disciplina para não adiantar código de produção enquanto ainda está escrevendo o teste da fase vermelha.

## P07 — Pirâmide de testes e duplas de teste

Quando usar teste unitário puro, quando usar banco SQLite real e como simular APIs externas sem acessar a internet.
- Contexto na prova: testar cálculos isolados (`debug/`) e ao mesmo tempo validar constraints SQLite (`UNIQUE`, `FOREIGN KEY`) e falhas HTTP da ViaCEP sem rede externa.
- Fontes (2026-11-30): https://martinfowler.com/articles/practical-test-pyramid.html e https://docs.python.org/3.12/library/http.server.html
- Aprendizado: o artigo da pirâmide alerta que mockar o próprio banco ou classes internas cria testes frágeis que passam mesmo com SQL errado; já `http.server` permite levantar um servidor HTTP real em `127.0.0.1` na porta efêmera `0` para responder `200`, `400`, `500` ou atrasar a resposta para forçar timeout real no cliente `httpx`.
- Decisão: usar testes unitários para cálculos puros e integração com SQLite temporário (`tmp_path`) + `ThreadingHTTPServer` local para ViaCEP/webhook conforme [ADR-02](adr/ADR-02-estrategia-testes.md) e [tests/app/test_parceiros.py](../tests/app/test_parceiros.py), descartando mockar `sqlite3` ou usar internet.
- Limitação: subir um `ThreadingHTTPServer` por teste adiciona alguns milissegundos na execução em comparação com funções mockadas em memória.

## P09 — Idempotency-Key e atomicidade

Como comparar payloads sem falso conflito por ordem de chaves JSON e evitar duplicação quando duas requisições idênticas chegam juntas.
- Contexto na prova: garantir replay exato por 24 horas, `409 idempotencia_conflito` para corpo diferente, independência entre rotas e unicidade sob concorrência em `POST /projetos`, `POST /projetos/{id}/atividades` e `POST /projetos/{id}/publicacao`.
- Fontes (2026-12-01): https://datatracker.ietf.org/doc/html/draft-ietf-httpapi-idempotency-key-header e https://www.sqlite.org/lang_transaction.html
- Aprendizado: a especificação IETF recomenda vincular a chave ao caminho da rota e à impressão digital (hash) do payload, rejeitando reutilização com corpo alterado (`409`/`422`); já a documentação do SQLite mostra que um `SELECT` comum antes de `INSERT` permite que duas conexões passem juntas, enquanto `BEGIN IMMEDIATE` serializa a escrita desde o início da transação.
- Decisão: implementar `executar_operacao_idempotente()` em [src/regras.py](../src/regras.py) conforme [ADR-03](adr/ADR-03-idempotencia.md), usando `PRIMARY KEY (rota, chave)`, SHA-256 de `json.dumps(..., sort_keys=True)` e `BEGIN IMMEDIATE`, comprovado por `threading.Barrier(2)` em [tests/app/test_projetos.py](../tests/app/test_projetos.py) (`CT-16`), descartando cache em memória ou `SELECT` fora de transação de escrita.
- Limitação: erros de validação anteriores à regra de negócio (`400`/`422`) não são gravados na tabela para não travar a chave quando o cliente apenas errou a formatação inicial.

## P11 — Transações, constraints e concorrência

Por que travas em memória (`threading.Lock`) não bastam numa API web e como tratar conflitos de integridade direto no banco.
- Contexto na prova: impedir e-mails duplicados em parceiros (`CT-08`), criações duplicadas com mesma chave (`CT-16`) e finalizações concorrentes da mesma atividade (`CT-25`) sem vazar erros internos de SQL.
- Fontes (2026-12-01): https://www.sqlite.org/lang_createtable.html e https://docs.python.org/3.12/library/sqlite3.html
- Aprendizado: um `threading.Lock` protege apenas threads dentro de um único processo Python; se a aplicação subir múltiplos processos workers, cada processo terá sua própria memória e deixará passar gravações conflitantes. Já constraints `UNIQUE`, `PRIMARY KEY` e `FOREIGN KEY ... ON DELETE RESTRICT` no banco valem para qualquer processo que acesse o arquivo SQLite, levantando `sqlite3.IntegrityError` quando violadas.
- Decisão: ativar `PRAGMA foreign_keys = ON`, `PRAGMA busy_timeout = 5000`, `BEGIN IMMEDIATE` em [src/banco.py](../src/banco.py) e capturar `sqlite3.IntegrityError` em [src/app.py](../src/app.py) convertendo para `409` padronizado conforme [ADR-01](adr/ADR-01-persistencia-transacoes.md), descartando depender apenas de `Lock` em memória.
- Limitação: como o SQLite trava o arquivo inteiro durante cada escrita (`BEGIN IMMEDIATE`), ele atende bem uma instância em volume único, mas para múltiplos servidores separados seria necessário migrar para PostgreSQL.

## P12 — GitHub Flow, pull requests e revisão

Como organizar branches e PRs trabalhando sozinho em uma semana e sem mexer na pasta `.github/`.
- Contexto na prova: dividir a entrega em pelo menos 8 issues e 6 PRs mantendo a `main` íntegra e sem criar workflows novos.
- Fontes (2026-11-25): https://www.atlassian.com/git/tutorials/comparing-workflows/feature-branch-workflow e https://docs.github.com/en/get-started/using-github/github-flow
- Aprendizado: o guia da Atlassian mostra que fluxos maiores (como ter branch `develop` separada da `main`) servem para ciclos longos de release, enquanto o GitHub Flow usa branches curtas indo direto para a `main` via PR.
- Decisão: abrir uma branch curta por issue (ex.: `docs/issue-2-planejamento`, `debug/issue-6-debugging`, `feat/issue-8-parceiros-viacep`, `feat/issue-10-projetos-idempotencia`, `feat/issue-12-atividades-relatorio`), revisar o próprio diff no PR com `Closes #N` como aplicado nos PRs `#3`, `#5`, `#7`, `#9` e `#11`, descartando usar uma branch `develop` intermediária.
- Limitação: como não podemos criar workflows novos em `.github/`, preciso rodar o `pytest` no meu PC antes de abrir cada PR e usar o `/auto-correcao` que já existe na issue `#1`.