from contextlib import asynccontextmanager
import logging
import sqlite3
import uuid

from fastapi import FastAPI, Path, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from src.banco import conexao_leitura, inicializar_banco, transacao_escrita
from src.integracoes import consultar_cep
from src.regras import ErroDominio, agora_iso, carregar_variante, normalizar_email

logger = logging.getLogger("conecta.api")
VARIANTE = carregar_variante()
LIMITE_PAGINACAO = int(VARIANTE["LIMITE_PAGINACAO"])


@asynccontextmanager
async def lifespan(_: FastAPI):
    inicializar_banco()
    yield


app = FastAPI(title="Conecta Comunidade API", version="1.0.0", lifespan=lifespan)


def obter_correlation_id(request: Request) -> str:
    existente = getattr(request.state, "correlation_id", "")
    if existente:
        return existente
    recebido = (request.headers.get("X-Correlation-ID") or "").strip()
    novo = recebido or f"01J{uuid.uuid4().hex[:23].upper()}"
    request.state.correlation_id = novo
    return novo


def resposta_problema(
    request: Request,
    status: int,
    code: str,
    title: str,
    detail: str,
    slug: str | None = None,
    errors: list[dict] | None = None,
) -> JSONResponse:
    cid = obter_correlation_id(request)
    corpo = {
        "type": f"https://example.test/problemas/{slug or code.replace('_', '-')}",
        "title": title,
        "status": status,
        "detail": detail,
        "instance": request.url.path,
        "code": code,
        "correlation_id": cid,
    }
    if errors is not None:
        corpo["errors"] = errors
    return JSONResponse(
        status_code=status,
        content=corpo,
        media_type="application/problem+json",
        headers={"X-Correlation-ID": cid},
    )


@app.middleware("http")
async def middleware_correlacao(request: Request, call_next):
    cid = obter_correlation_id(request)
    resposta = await call_next(request)
    resposta.headers["X-Correlation-ID"] = cid
    return resposta


@app.exception_handler(ErroDominio)
async def tratar_erro_dominio(request: Request, exc: ErroDominio):
    return resposta_problema(request, exc.status, exc.code, exc.title, exc.detail, exc.slug)


@app.exception_handler(RequestValidationError)
async def tratar_erro_validacao(request: Request, exc: RequestValidationError):
    erros_brutos = exc.errors()
    if any(e.get("type") == "json_invalid" for e in erros_brutos):
        return resposta_problema(
            request,
            400,
            "json_invalido",
            "JSON inválido",
            "O corpo da requisição contém JSON malformado.",
        )

    if any(e.get("loc", [None])[0] in ("query", "path") for e in erros_brutos):
        return resposta_problema(
            request,
            400,
            "parametro_invalido",
            "Parâmetro inválido",
            "Um ou mais parâmetros informados na URL são inválidos.",
        )

    if any(
        e.get("loc", [None])[0] == "header"
        and "idempotency-key" in str(e.get("loc", "")).lower()
        for e in erros_brutos
    ):
        return resposta_problema(
            request,
            422,
            "idempotency_key_invalida",
            "Chave de idempotência inválida",
            "O cabeçalho Idempotency-Key é obrigatório e deve ter entre 8 e 100 caracteres.",
        )

    lista_erros = []
    for item in erros_brutos:
        loc = item.get("loc", ())
        campo = ".".join(str(p) for p in loc[1:]) if len(loc) > 1 else "body"
        lista_erros.append({"field": campo, "message": item.get("msg", "Valor inválido")})

    return resposta_problema(
        request,
        422,
        "validacao_falhou",
        "Erro de validação",
        "Os campos enviados não atendem às regras de validação.",
        errors=lista_erros,
    )


@app.exception_handler(Exception)
async def tratar_erro_inesperado(request: Request, exc: Exception):
    cid = obter_correlation_id(request)
    logger.error("Erro interno inesperado correlation_id=%s tipo=%s", cid, type(exc).__name__)
    return resposta_problema(
        request,
        500,
        "erro_interno",
        "Erro interno do servidor",
        "Ocorreu um erro interno ao processar a requisição.",
    )


class ParceiroPost(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: str = Field(..., min_length=3, max_length=100)
    email: str = Field(..., min_length=5, max_length=254)
    cep: str = Field(..., pattern=r"^[0-9]{8}$")
    complemento: str | None = Field(default=None, max_length=120)

    @field_validator("nome")
    @classmethod
    def validar_nome(cls, valor: str) -> str:
        limpo = valor.strip()
        if len(limpo) < 3 or len(limpo) > 100:
            raise ValueError("Nome deve ter entre 3 e 100 caracteres úteis")
        return limpo

    @field_validator("email")
    @classmethod
    def validar_email(cls, valor: str) -> str:
        return normalizar_email(valor)


class ParceiroPut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: str = Field(..., min_length=3, max_length=100)
    email: str = Field(..., min_length=5, max_length=254)
    cep: str = Field(..., pattern=r"^[0-9]{8}$")
    complemento: str | None = Field(..., max_length=120)

    @field_validator("nome")
    @classmethod
    def validar_nome(cls, valor: str) -> str:
        limpo = valor.strip()
        if len(limpo) < 3 or len(limpo) > 100:
            raise ValueError("Nome deve ter entre 3 e 100 caracteres úteis")
        return limpo

    @field_validator("email")
    @classmethod
    def validar_email(cls, valor: str) -> str:
        return normalizar_email(valor)


class ParceiroPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ativo: StrictBool


@app.get("/saude")
def verificar_saude():
    return {"status": "ok", "versao": "1.0.0"}


@app.post("/parceiros", status_code=201)
def criar_parceiro(dados: ParceiroPost, request: Request):
    cid = obter_correlation_id(request)
    with conexao_leitura() as conn:
        ja_existe = conn.execute(
            "SELECT id FROM parceiros WHERE email = ?", (dados.email,)
        ).fetchone()
        if ja_existe:
            raise ErroDominio(409, "email_em_uso", "Conflito de negócio", "O e-mail informado já está em uso.")

    endereco = consultar_cep(dados.cep, cid)
    instante = agora_iso()

    try:
        with transacao_escrita() as conn:
            cursor = conn.execute(
                """
                INSERT INTO parceiros
                    (nome, email, cep, logradouro, bairro, cidade, uf, complemento, ativo, criado_em, atualizado_em)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    dados.nome,
                    dados.email,
                    dados.cep,
                    endereco["logradouro"],
                    endereco["bairro"],
                    endereco["cidade"],
                    endereco["uf"],
                    dados.complemento,
                    instante,
                    instante,
                ),
            )
            linha = conn.execute(
                "SELECT * FROM parceiros WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
    except sqlite3.IntegrityError as erro:
        raise ErroDominio(
            409, "email_em_uso", "Conflito de negócio", "O e-mail informado já está em uso."
        ) from erro

    return {
        "id": linha["id"],
        "nome": linha["nome"],
        "email": linha["email"],
        "cep": linha["cep"],
        "logradouro": linha["logradouro"],
        "bairro": linha["bairro"],
        "cidade": linha["cidade"],
        "uf": linha["uf"],
        "complemento": linha["complemento"],
        "ativo": bool(linha["ativo"]),
        "criado_em": linha["criado_em"],
        "atualizado_em": linha["atualizado_em"],
    }


@app.get("/parceiros")
def listar_parceiros(
    pagina: int = Query(default=1, ge=1),
    tamanho: int = Query(default=LIMITE_PAGINACAO, ge=1, le=50),
    nome: str | None = Query(default=None),
    ativo: str | None = Query(default=None),
):
    filtros = []
    parametros = []

    if nome is not None and nome.strip():
        filtros.append("minusculo(nome) LIKE ?")
        parametros.append(f"%{nome.strip().lower()}%")

    if ativo is not None:
        if ativo not in ("true", "false"):
            raise ErroDominio(
                400,
                "parametro_invalido",
                "Parâmetro inválido",
                "O filtro ativo aceita somente true ou false.",
            )
        filtros.append("ativo = ?")
        parametros.append(1 if ativo == "true" else 0)

    clausula_where = f"WHERE {' AND '.join(filtros)}" if filtros else ""
    deslocamento = (pagina - 1) * tamanho

    with conexao_leitura() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) FROM parceiros {clausula_where}", parametros
        ).fetchone()[0]
        linhas = conn.execute(
            f"SELECT * FROM parceiros {clausula_where} ORDER BY id ASC LIMIT ? OFFSET ?",
            [*parametros, tamanho, deslocamento],
        ).fetchall()

    total_paginas = (total + tamanho - 1) // tamanho if total > 0 else 0
    itens = [
        {
            "id": r["id"],
            "nome": r["nome"],
            "email": r["email"],
            "cep": r["cep"],
            "logradouro": r["logradouro"],
            "bairro": r["bairro"],
            "cidade": r["cidade"],
            "uf": r["uf"],
            "complemento": r["complemento"],
            "ativo": bool(r["ativo"]),
            "criado_em": r["criado_em"],
            "atualizado_em": r["atualizado_em"],
        }
        for r in linhas
    ]
    return {
        "dados": itens,
        "paginacao": {
            "pagina": pagina,
            "tamanho": tamanho,
            "total": total,
            "total_paginas": total_paginas,
        },
    }


@app.get("/parceiros/{id}")
def detalhar_parceiro(id: int = Path(..., ge=1)):
    with conexao_leitura() as conn:
        linha = conn.execute("SELECT * FROM parceiros WHERE id = ?", (id,)).fetchone()
    if not linha:
        raise ErroDominio(
            404, "parceiro_nao_encontrado", "Recurso não encontrado", f"O parceiro {id} não existe."
        )
    return {
        "id": linha["id"],
        "nome": linha["nome"],
        "email": linha["email"],
        "cep": linha["cep"],
        "logradouro": linha["logradouro"],
        "bairro": linha["bairro"],
        "cidade": linha["cidade"],
        "uf": linha["uf"],
        "complemento": linha["complemento"],
        "ativo": bool(linha["ativo"]),
        "criado_em": linha["criado_em"],
        "atualizado_em": linha["atualizado_em"],
    }


@app.put("/parceiros/{id}")
def atualizar_parceiro(dados: ParceiroPut, request: Request, id: int = Path(..., ge=1)):
    cid = obter_correlation_id(request)
    with conexao_leitura() as conn:
        atual = conn.execute("SELECT * FROM parceiros WHERE id = ?", (id,)).fetchone()
        if not atual:
            raise ErroDominio(
                404, "parceiro_nao_encontrado", "Recurso não encontrado", f"O parceiro {id} não existe."
            )
        conflito = conn.execute(
            "SELECT id FROM parceiros WHERE email = ? AND id != ?", (dados.email, id)
        ).fetchone()
        if conflito:
            raise ErroDominio(
                409, "email_em_uso", "Conflito de negócio", "O e-mail informado já está em uso."
            )

    if dados.cep != atual["cep"]:
        endereco = consultar_cep(dados.cep, cid)
    else:
        endereco = {
            "logradouro": atual["logradouro"],
            "bairro": atual["bairro"],
            "cidade": atual["cidade"],
            "uf": atual["uf"],
        }

    instante = agora_iso()
    try:
        with transacao_escrita() as conn:
            conn.execute(
                """
                UPDATE parceiros
                SET nome = ?, email = ?, cep = ?, logradouro = ?, bairro = ?,
                    cidade = ?, uf = ?, complemento = ?, atualizado_em = ?
                WHERE id = ?
                """,
                (
                    dados.nome,
                    dados.email,
                    dados.cep,
                    endereco["logradouro"],
                    endereco["bairro"],
                    endereco["cidade"],
                    endereco["uf"],
                    dados.complemento,
                    instante,
                    id,
                ),
            )
            linha = conn.execute("SELECT * FROM parceiros WHERE id = ?", (id,)).fetchone()
    except sqlite3.IntegrityError as erro:
        raise ErroDominio(
            409, "email_em_uso", "Conflito de negócio", "O e-mail informado já está em uso."
        ) from erro

    return {
        "id": linha["id"],
        "nome": linha["nome"],
        "email": linha["email"],
        "cep": linha["cep"],
        "logradouro": linha["logradouro"],
        "bairro": linha["bairro"],
        "cidade": linha["cidade"],
        "uf": linha["uf"],
        "complemento": linha["complemento"],
        "ativo": bool(linha["ativo"]),
        "criado_em": linha["criado_em"],
        "atualizado_em": linha["atualizado_em"],
    }


@app.patch("/parceiros/{id}")
def alterar_ativo_parceiro(dados: ParceiroPatch, id: int = Path(..., ge=1)):
    instante = agora_iso()
    with transacao_escrita() as conn:
        atual = conn.execute("SELECT * FROM parceiros WHERE id = ?", (id,)).fetchone()
        if not atual:
            raise ErroDominio(
                404, "parceiro_nao_encontrado", "Recurso não encontrado", f"O parceiro {id} não existe."
            )
        if not dados.ativo:
            ativos = conn.execute(
                "SELECT COUNT(*) FROM projetos WHERE parceiro_id = ? AND status = 'ativo'",
                (id,),
            ).fetchone()[0]
            if ativos > 0:
                raise ErroDominio(
                    409,
                    "parceiro_com_projetos_ativos",
                    "Conflito de negócio",
                    "Parceiro possui projeto ativo e não pode ser desativado.",
                )
        conn.execute(
            "UPDATE parceiros SET ativo = ?, atualizado_em = ? WHERE id = ?",
            (1 if dados.ativo else 0, instante, id),
        )
        linha = conn.execute("SELECT * FROM parceiros WHERE id = ?", (id,)).fetchone()

    return {
        "id": linha["id"],
        "nome": linha["nome"],
        "email": linha["email"],
        "cep": linha["cep"],
        "logradouro": linha["logradouro"],
        "bairro": linha["bairro"],
        "cidade": linha["cidade"],
        "uf": linha["uf"],
        "complemento": linha["complemento"],
        "ativo": bool(linha["ativo"]),
        "criado_em": linha["criado_em"],
        "atualizado_em": linha["atualizado_em"],
    }


@app.delete("/parceiros/{id}", status_code=204)
def remover_parceiro(id: int = Path(..., ge=1)):
    with transacao_escrita() as conn:
        atual = conn.execute("SELECT id FROM parceiros WHERE id = ?", (id,)).fetchone()
        if not atual:
            raise ErroDominio(
                404, "parceiro_nao_encontrado", "Recurso não encontrado", f"O parceiro {id} não existe."
            )
        vinculos = conn.execute(
            "SELECT COUNT(*) FROM projetos WHERE parceiro_id = ?", (id,)
        ).fetchone()[0]
        if vinculos > 0:
            raise ErroDominio(
                409,
                "parceiro_com_projetos",
                "Conflito de negócio",
                "Parceiro possui projetos vinculados e não pode ser excluído.",
            )
        conn.execute("DELETE FROM parceiros WHERE id = ?", (id,))
    return Response(status_code=204)