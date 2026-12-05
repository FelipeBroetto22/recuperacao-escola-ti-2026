# Conecta Comunidade — API de Extensão Comunitária

API REST desenvolvida para gerenciar o cadastro de organizações parceiras (com resolução de endereço via CEP), projetos de extensão universitária, atividades de voluntariado, relatórios consolidados de horas e publicação assíncrona de eventos assinados em webhook.

## 1. Parâmetros da Variante (`variante/params.json`)

- **`PORTA_API`**: `8109` (porta externa usada na correção; dentro do container a aplicação escuta na porta `8080`)
- **`LIMITE_PAGINACAO`**: `10` (tamanho padrão das listagens quando `tamanho` não é informado)
- **`HORAS_LIMITE_ATIVIDADE`**: `8` (`800` centésimos de hora por atividade na API)
- **`TENTATIVAS_WEBHOOK`**: `3` (1 tentativa inicial + até 2 retentativas em falhas transitórias)

## 2. Arquitetura e Navegação nos Artefatos

A aplicação usa **Python 3.12**, **FastAPI**, **`sqlite3` nativo** (com `WAL`, `FOREIGN KEY` e transações `BEGIN IMMEDIATE`), **`httpx`** e **`pytest`**.

```text
.
├── Containerfile                 # Imagem não-root na porta 8080 com volume /data e HEALTHCHECK
├── .dockerignore                 # Exclusão de ambiente virtual, git, testes e bancos locais
├── .env.example                  # Variáveis de configuração com valores fictícios seguros
├── requirements.txt              # Dependências fixadas para build reproduzível
├── src/
│   ├── banco.py                  # Inicialização do schema SQLite e controle de transações
│   ├── regras.py                 # Idempotência atômica, datas UTC, paginação e cálculo Decimal
│   ├── integracoes.py            # Cliente ViaCEP e worker da Outbox com HMAC-SHA256
│   ├── app.py                    # 22 rotas HTTP, validações e erros RFC 9457
│   └── mocks_locais.py           # Servidores simulados locais e roteiro executável de aceite
├── tests/app/                    # Suíte automatizada de integração e concorrência sem internet
├── debug/                        # Correções D01-D04, testes de regressão e diagnostico.md
├── docs/                         # Constituição, spec, plano, OpenAPI 3.1, pesquisa e 5 ADRs
└── evidencias/                   # Ciclos de TDD (ciclo-01..03) e checklist-final.md
```

Documentos principais de engenharia:
- Especificação e regras: [`docs/constitution.md`](docs/constitution.md), [`docs/spec.md`](docs/spec.md), [`docs/plan.md`](docs/plan.md), [`docs/tasks.md`](docs/tasks.md) e [`docs/tests.md`](docs/tests.md)
- Contrato OpenAPI 3.1: [`docs/openapi.yaml`](docs/openapi.yaml)
- Decisões arquiteturais (ADRs): [`ADR-01`](docs/adr/ADR-01-persistencia-transacoes.md), [`ADR-02`](docs/adr/ADR-02-estrategia-testes.md), [`ADR-03`](docs/adr/ADR-03-idempotencia.md), [`ADR-04`](docs/adr/ADR-04-retentativas-webhook.md) e [`ADR-05`](docs/adr/ADR-05-formato-tratamento-erros.md)
- Pesquisa aplicada e fontes: [`docs/pesquisa.md`](docs/pesquisa.md) e [`FONTES.md`](FONTES.md)
- Debugging e ciclos de TDD: [`debug/diagnostico.md`](debug/diagnostico.md), [`ciclo-01.md`](evidencias/tdd/ciclo-01.md), [`ciclo-02.md`](evidencias/tdd/ciclo-02.md), [`ciclo-03.md`](evidencias/tdd/ciclo-03.md) e [`checklist-final.md`](evidencias/revisao/checklist-final.md)

## 3. Variáveis de Configuração

| Variável | Padrão | Finalidade |
| --- | --- | --- |
| `DATABASE_PATH` | `./conecta.db` (`/data/conecta.db` no container) | Caminho do arquivo SQLite |
| `VIACEP_BASE_URL` | `https://viacep.com.br/ws` | Base URL do provedor de CEP (apontar para mock local nos testes/demos) |
| `HTTP_TIMEOUT_MS` | `2000` | Timeout explícito de conexão e leitura na consulta de CEP (ms) |
| `WEBHOOK_URL` | *(obrigatório para publicar)* | Endpoint HTTP receptor dos eventos `projeto.publicado` |
| `WEBHOOK_SECRET` | *(obrigatório para publicar)* | Segredo usado para assinar o corpo bruto com `HMAC-SHA256` |
| `WEBHOOK_TIMEOUT_MS` | `3000` | Timeout explícito de entrega do webhook (ms) |
| `WEBHOOK_MAX_RETRY_AFTER_S` | `60` | Teto máximo em segundos aplicado ao cabeçalho `Retry-After` |

## 4. Como Rodar Localmente (Sem Container)

Requisitos: Python `3.12+`.

1. Criar o ambiente virtual e instalar as dependências:

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

2. (Opcional) Subir os servidores locais simulados de ViaCEP (`127.0.0.1:9001`) e Webhook (`127.0.0.1:9002`) em um terminal separado para testar tudo sem internet:

```bash
python -m src.mocks_locais
```

*(No mock local, o CEP `99999999` simula CEP inexistente `422` e o CEP `50000500` simula falha `500`/`503`; qualquer outro CEP de 8 dígitos retorna endereço válido).*

3. Inicializar/migrar o banco SQLite de forma reproduzível e subir a API local na porta `8109`:

```bash
export DATABASE_PATH=./conecta.db
export VIACEP_BASE_URL=http://127.0.0.1:9001/ws
export WEBHOOK_URL=http://127.0.0.1:9002/hook
export WEBHOOK_SECRET=segredo-ficticio-exemplo-conecta-2026

python -m src.banco
uvicorn src.app:app --host 127.0.0.1 --port 8109
```

*(No PowerShell do Windows, defina com `$env:VIACEP_BASE_URL="http://127.0.0.1:9001/ws"` etc.).*

4. Processar eventos pendentes da tabela `outbox_eventos` (lote único ou modo contínuo):

```bash
python -m src.integracoes
# ou contínuo: python -m src.integracoes --loop
```

## 5. Como Rodar com Docker / Container

A imagem instala dependências com cache separado, roda sob usuário não-root (`appuser`), expõe a porta interna `8080`, verifica `/saude` via `HEALTHCHECK` e persiste o SQLite no volume `/data`:

```bash
docker build -f Containerfile -t conecta-comunidade .
docker run --rm -p 8109:8080 \
  -v conecta-data:/data \
  --env-file .env.example \
  conecta-comunidade
```

Para executar o worker da outbox apontando para o mesmo volume `/data`:

```bash
docker run --rm -v conecta-data:/data --env-file .env.example \
  conecta-comunidade python -m src.integracoes
```

## 6. Testes Automatizados e Roteiro de Aceite (100% Offline)

Rodar toda a suíte automatizada (`debug/` + `tests/app/`, sem depender de internet):

```bash
pytest -v
```

Executar o roteiro automatizado dos **12 cenários de aceite** da Seção 31 ponta a ponta:

```bash
python -m src.mocks_locais --roteiro
```

## 7. Exemplo Rápido de Uso (Dados Fictícios)

```bash
curl -X POST http://localhost:8109/parceiros \
  -H "Content-Type: application/json" \
  -d '{"nome":"Associacao Horizonte","email":"contato@horizonte.test","cep":"01001000","complemento":"Sala 2"}'

curl -X POST http://localhost:8109/projetos \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: chave-exemplo-projeto-01" \
  -d '{"titulo":"Oficina de Leitura","descricao":"Encontros semanais na biblioteca comunitaria.","parceiro_id":1,"horas_previstas_centesimos":400}'
```

## 8. Limitações Conhecidas da Primeira Versão

1. **Ausência de autenticação e autorização:** conforme orientado no enunciado (Seção 30), não foi adicionada autenticação fictícia; em produção seria necessário proteger rotas de escrita por OAuth2/JWT e escopo por organização.
2. **Escrita concentrada em arquivo SQLite único:** atende com segurança transacional uma instância acoplada ao volume `/data`, mas escalonamento horizontal com múltiplos containers exigiria migração para PostgreSQL.
3. **Segredo único de webhook:** `WEBHOOK_SECRET` aceita uma chave ativa por vez; rotação sem janela de indisponibilidade pediria validação simultânea de chave atual e anterior.
4. **CI de testes da aplicação:** como `.github/` é caminho protegido do template, a suíte `pytest` é executada localmente antes de cada PR e complementada pelos checks oficiais do `/auto-correcao`.

## Fluxo no Dify (consulta de CEPs)

DSL em [`dify/ceps.yml`](dify/ceps.yml), app do tipo Workflow. No Dify: **Criar → Importar App**.
Consulta no máximo 5 CEPs por execução, os primeiros do texto.

Entrada de teste (três CEPs existentes e um inexistente):

```
Entregas: 01001000, 20040002 e 30130010; tambem 99999999.
```

Esperado: tabela em Markdown com as três primeiras linhas preenchidas e `99999999` como "não encontrado".
Um texto sem sequência de exatamente 8 dígitos devolve o aviso de que nenhum CEP foi encontrado.

