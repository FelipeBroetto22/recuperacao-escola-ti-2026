---
name: endpoint-de-leitura
description: Use ao adicionar à API do Conecta Comunidade uma rota GET que lê ou agrega dados de projetos e atividades (relatórios, totais, rankings), sem alterar o banco.
---

# Adicionar uma rota de leitura agregada

1. **Contrato.** Leia em `docs/openapi.yaml` as rotas parecidas e o schema `ProblemDetails`.
2. **Especificação.** Escreva critérios numerados em `docs/<assunto>/spec.md`: formato da resposta, quais
   status de atividade entram, ordenação e desempate, limite, vazio e inexistente. Anote cada dúvida com a
   decisão tomada.
3. **Teste primeiro.** Crie `tests/app/test_<assunto>.py` a partir da especificação, usando como modelo a
   fixture de `tests/app/test_atividades.py`. Cubra vazio, 404, status que não contam, limites e empates.
4. **Veja falhar.** `docker compose --profile testes build testes` e `docker compose run --rm testes`.
5. **Regra pura** em `src/regras.py`: função que recebe linhas e devolve o dicionário, sem banco nem HTTP. Parâmetros
   da variante deste trabalho estão em `variante/te.json` (`carregar_variante()` lê outro arquivo, o `params.json`).
6. **Rota** em `src/app.py`: `conexao_leitura()`, SQL com `?`, e `ErroDominio(404, "projeto_nao_encontrado", ...)`
   quando o projeto não existir. Compare com `relatorio_projeto`.
7. **Verde.** Repita o passo 4 sem alterar os testes.
8. **Contrato e README.** Documente a rota em `docs/openapi.yaml` e no `README.md`.
9. **Confira pela porta real.** `docker compose up -d --build` (sem `--build` a `api` continua com o código antigo) e chame `http://localhost:8137/<rota>`.
