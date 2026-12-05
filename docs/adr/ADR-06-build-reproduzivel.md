# ADR-06 — Build reproduzível: lock completo com hashes, base por digest e stage de testes

Status: Aceito

## Contexto

O enunciado afirma que a suíte original falha quando roda num container construído do zero a partir
da base `1746ad4`. Investiguei em 05/12/2026, com Docker 29.10.1, sem alterar nenhum arquivo do repositório.

**O que quebrou.** A imagem gerada pelo `Containerfile` com `--no-cache` não roda a suíte:

```
$ docker build --no-cache -f Containerfile -t te-original:base .
$ docker run --rm te-original:base python -m pytest -q
no tests ran in 0.00s
exit=5
```

O código de saída 5 do pytest significa "nenhum teste coletado" e conta como falha. O `.dockerignore`
exclui `tests/`, `docs/` e `scripts/`, e o `Containerfile` copia só `src/` e `variante/`, então não há
`tests/`, `debug/` nem `pyproject.toml` (que define `testpaths`) dentro da imagem.

**A falha que estava por vir.** Montei a suíte dentro da mesma imagem, primeiro com rede e depois com
`--network none`, e os 55 testes passaram. Mas o `pip freeze` mostrou o problema de fundo: o
`requirements.txt` declarava 5 pacotes e a imagem instalou **22**. As versões dos 17 transitivos são
escolhidas pelo PyPI no instante do build:

| Declarado | Instalado sem estar declarado (05/12/2026) |
| --- | --- |
| `fastapi`, `uvicorn`, `httpx`, `pydantic`, `pytest` | `starlette==1.10.0`, `opentelemetry-api==1.46.1`, `annotated-doc==0.0.7`, `pydantic_core==2.50.5`, `anyio==4.16.0`, `h11`, `httpcore`, `certifi`, `idna`, `click`, ... |

A suíte já emite dois avisos de remoção vindos justamente desses transitivos:

```
StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
DeprecationWarning: The opentelemetry._logs module is deprecated since version 1.46.0 ...
```

No dia em que um `starlette` novo remover o suporte a `httpx` no `TestClient`, o
`from fastapi.testclient import TestClient` falha na coleta e os 55 testes caem juntos, sem que
ninguém tenha mudado uma linha do repositório. A base `python:3.12-slim` também não estava fixa: o mesmo
`FROM` já trouxe o Python 3.12.16 e o pip 25.0.1, e trará outros amanhã.

**Como cheguei à causa.**
1. Rodei a instalação exata do `Containerfile` (`pip install --no-cache-dir -r requirements.txt`)
   num `python:3.12-slim` limpo e comparei o `pip freeze` com o `requirements.txt`: 22 instalados contra 5 declarados.
2. Construí a imagem oficial com `--no-cache` e rodei o pytest dentro dela: exit 5, sem testes.
3. Montei `tests/`, `debug/` e `pyproject.toml` na mesma imagem, como `appuser` e sem rede: 55 passaram.
   Isso descarta erro no código e aponta para o empacotamento e para a resolução de dependências.
4. Rodei com `-W default` para mostrar os avisos de remoção e identifiquei quais transitivos os causam.

## Alternativas consideradas

1. **Fixar só o `starlette` no `requirements.txt`.** Resolve o sintoma de hoje, mas deixa os outros 16
   transitivos soltos, que podem quebrar do mesmo jeito.
2. **`pip freeze > requirements.txt`.** Fixa as versões, mas sem hashes: um arquivo republicado com a
   mesma versão passaria. Além disso, o resultado depende da máquina onde o freeze foi gerado.
3. **Trocar para `uv` ou Poetry.** Também resolvem, mas trocam a ferramenta do projeto e o que a
   disciplina ensinou sobre instalações repetíveis no pip, sem ganho para o objetivo.
4. **`requirements.in` + `pip-compile --generate-hashes` dentro da imagem base, instalação com
   `--require-hashes --no-deps`, base fixada por digest e stage próprio de testes.**

## Decisão

Adotei a alternativa 4:

- `requirements.in`: as 5 dependências diretas, num arquivo legível.
- `requirements.txt`: **gerado** por `pip-tools==7.7.0` (`pip-compile --generate-hashes --strip-extras --allow-unsafe`)
  **dentro de** `python:3.12-slim@sha256:5b5fe805…`. Na entrega do item A eram 22 pacotes com versão exata e 182 hashes `sha256`; com o SDK `mcp` (item C) passaram a 38 pacotes e 498 hashes, sem mudar nenhuma versão anterior.
  Gerar no Linux importa porque os wheels e os marcadores de plataforma são os do container, não os do Windows.
- `Dockerfile`: `FROM python:3.12-slim@sha256:5b5fe805…`, o que fixa Python, pip e sistema;
  `pip install --require-hashes --no-deps -r requirements.txt` seguido de `pip check`.
- Stages: `testes` (código, suíte, `docs/`, `scripts/`, `pyproject.toml`, com `DATABASE_PATH=/tmp/testes.db`)
  e `runtime` (só `src/` e `variante/`). O `.dockerignore` deixou de excluir `tests/`, `docs/` e `scripts/`;
  o que vai para cada imagem é decidido pelos `COPY` de cada stage.

Verificação (05/12/2026):

```
$ docker build --no-cache --target testes -t te:testes .
$ docker run --rm --network none te:testes
55 passed, 2 warnings
$ diff <(pip freeze da imagem) <(pacotes do requirements.txt)    -> idênticos
```

## Consequências

**Positivas.**
- Todo build instala o mesmo conjunto: o pip não resolve nada (`--no-deps`), não aceita outro arquivo
  (`--require-hashes`) e a base não muda (digest).
- Um transitivo esquecido no lock faz o build falhar na hora, em vez de baixar uma versão qualquer.
- A suíte roda dentro da imagem e sem rede.

**Negativas.**
- Atualizar uma dependência exige regenerar o lock com o comando que está no topo do `requirements.in`
  e revisar o diff.
- O digest prende a imagem a correções de segurança antigas; atualizar a base vira uma decisão explícita.
- Os dois avisos de remoção continuam aparecendo, mas agora são inofensivos: a versão que os emite está
  congelada. A troca para `httpx2` fica para uma atualização planejada do lock.
- Dependências novas do trabalho (por exemplo o SDK `mcp`, no item C) entram pelo `requirements.in`
  e pela regeneração do lock, nunca por um `pip install` solto.
