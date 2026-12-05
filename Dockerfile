# Build reproduzível (item A) — ver docs/adr/ADR-06-build-reproduzivel.md
#
# - Base fixada por DIGEST: o mesmo Python, o mesmo pip (25.0.1) e o mesmo Debian em todo build.
# - requirements.txt é um lock COMPLETO (fecho transitivo) com hashes, gerado a partir de
#   requirements.in dentro desta mesma imagem. --require-hashes recusa qualquer arquivo
#   diferente do registrado; --no-deps impede o pip de resolver (e baixar) algo fora do lock.
# - Stages:
#     testes   -> serviço "testes": código + suíte + docs/ + scripts/ (itens A, B e F)
#     runtime  -> api, mocks, mcp e assistente (imagem enxuta, sem a suíte). É o stage padrão.

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --require-hashes --no-deps -r requirements.txt \
    && pip check

RUN useradd --create-home --shell /sbin/nologin appuser \
    && mkdir -p /data \
    && chown -R appuser:appuser /app /data


# ---------------------------------------------------------------------------
FROM base AS testes

# Banco próprio, fora do volume da api (item B).
ENV DATABASE_PATH=/tmp/testes.db

# O .dockerignore deixa entrar tudo que é texto do repositório (tests/, debug/, docs/,
# scripts/, pyproject.toml, ...) e barra só .git, ambientes virtuais, caches e bancos.
COPY --chown=appuser:appuser . .

USER appuser

CMD ["python", "-m", "pytest", "-q"]


# ---------------------------------------------------------------------------
FROM base AS runtime

ENV DATABASE_PATH=/data/conecta.db

COPY --chown=appuser:appuser variante/ ./variante/
COPY --chown=appuser:appuser src/ ./src/

VOLUME ["/data"]

USER appuser

EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/saude', timeout=2)" || exit 1

CMD ["uvicorn", "src.app:app", "--host", "0.0.0.0", "--port", "8080"]
