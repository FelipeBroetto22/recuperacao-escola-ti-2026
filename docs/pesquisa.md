# Pesquisa Aplicada

## P01 — SDD e rastreabilidade

Como não esquecer nenhuma regra de negócio na hora de programar e testar a API (são 3 recursos e 22 regras no enunciado).
- Contexto na prova: muitos requisitos cruzados entre parceiros, projetos, atividades, CEP e webhook que precisavam virar testes verificáveis.
- Fontes (2026-11-25): https://github.com/github/spec-kit e https://martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html
- Aprendizado: o Spec Kit divide o projeto em `constitution`, `spec`, `plan` e `tasks` antes do código, enquanto o artigo no site do Martin Fowler mostra que a especificação perde valor se ficar abandonada depois da primeira entrega.
- Decisão: usar códigos curtos (`RF-xx`, `RNF-xx`, `RN-xx`, `CT-xx`) já em [docs/tasks.md](tasks.md), [docs/spec.md](spec.md) e [docs/tests.md](tests.md), descartando deixar requisitos apenas descritos em texto corrido sem código identificador.
- Limitação: a conferência desses códigos entre documentos, testes e PRs continua dependendo de revisão humana a cada entrega.

## P05 — Dinheiro, horas e arredondamento

Por que contas com `float` e `round()` dão diferença em horas e percentuais, e como arredondar sempre metade para cima.
- Contexto na prova: o caso `D01` e o relatório `GET /projetos/{id}/relatorio` (`RF-08`) acumulam horas e exigem percentual em duas casas decimais com regra `half-up`.
- Fontes (2026-11-29): https://docs.python.org/3.12/tutorial/floatingpoint.html e https://docs.python.org/3.12/library/decimal.html
- Aprendizado: o tutorial oficial mostra que frações decimais como `0.1` ou `2.675` não têm representação exata em binário (`2.675` vira `2.67499999999999982...`), fazendo `round(2.675, 2)` cair para `2.67`; além disso, o `round()` padrão usa *round-half-to-even* (`round(3.125, 2)` vira `3.12`). Já a documentação do módulo `decimal` mostra como operar em base 10 exata com `ROUND_HALF_UP`.
- Decisão: guardar horas na API sempre como inteiros em centésimos (`125` = 1h15) e calcular percentuais usando `Decimal` + `quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)`, rejeitando `float` e `round()`. Aplicado em [debug/casos.py](../debug/casos.py) e testado em [debug/test_debug.py](../debug/test_debug.py) (`CT-01`).
- Limitação: operações com `Decimal` são mais verbosas e lentas em CPU do que `float`, mas para relatórios administrativos o ganho de exatidão compensa totalmente.

## P06 — TDD e ciclo red–green–refactor

Qual a diferença real entre ver o teste falhar antes de programar e escrever todos os testes só depois do código pronto.
- Contexto na prova: necessidade de resolver os 4 casos de debugging (`D01` a `D04`) sem mascarar sintomas e conduzir os ciclos obrigatórios de TDD na API.
- Fontes (2026-11-29): https://martinfowler.com/bliki/TestDrivenDevelopment.html e https://docs.pytest.org/en/stable/how-to/assert.html
- Aprendizado: Martin Fowler destaca que a etapa *Red* testa o próprio teste (um teste que nunca falhou pode estar passando por acidente, testando a condição errada) e que pular o *Refactor* acumula código confuso; já o guia do `pytest` mostra como validar valores e exceções específicas com `assert` direto e `pytest.raises(..., match=...)`.
- Decisão: registrar primeiro o commit `test(red)` com os testes falhando contra o código defeituoso antes do commit `fix(green)` / `feat(green)`, rejeitando entregar código e teste juntos num único commit sem histórico da falha. Aplicado na branch do PR `#7` e em [debug/test_debug.py](../debug/test_debug.py).
- Limitação: exige disciplina para não adiantar código de produção enquanto ainda está escrevendo o teste da fase vermelha.

## P12 — GitHub Flow, pull requests e revisão

Como organizar branches e PRs trabalhando sozinho em uma semana e sem mexer na pasta `.github/`.
- Contexto na prova: dividir a entrega em pelo menos 8 issues e 6 PRs mantendo a `main` íntegra e sem criar workflows novos.
- Fontes (2026-11-25): https://www.atlassian.com/git/tutorials/comparing-workflows/feature-branch-workflow e https://docs.github.com/en/get-started/using-github/github-flow
- Aprendizado: o guia da Atlassian mostra que fluxos maiores (como ter branch `develop` separada da `main`) servem para ciclos longos de release, enquanto o GitHub Flow usa branches curtas indo direto para a `main` via PR.
- Decisão: abrir uma branch curta por issue (ex.: `docs/issue-2-planejamento`, `debug/issue-6-debugging`), revisar o próprio diff no PR com `Closes #N` como aplicado nos PRs `#3` e `#5` e em [docs/tasks.md](tasks.md), descartando usar uma branch `develop` intermediária.
- Limitação: como não podemos criar workflows novos em `.github/`, preciso rodar o `pytest` no meu PC antes de abrir cada PR e usar o `/auto-correcao` que já existe na issue `#1`.