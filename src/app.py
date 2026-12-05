from contextlib import asynccontextmanager
import json
import logging
import sqlite3
from typing import Literal
import uuid

from fastapi import FastAPI, Header, Path, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    field_validator,
    model_validator,
)

from src.banco import conexao_leitura, inicializar_banco, transacao_escrita
from src.integracoes import consultar_cep, obter_config_webhook
from src.regras import (
    ErroDominio,
    agora_iso,
    agregar_voluntarios,
    carregar_limite_voluntarios,
    carregar_variante,
    consolidar_relatorio,
    envelope_paginacao,
    executar_operacao_idempotente,
    normalizar_email,
    normalizar_instante_iso,
)

logger = logging.getLogger("conecta.api")
VARIANTE = carregar_variante()
LIMITE_VOLUNTARIOS = carregar_limite_voluntarios()
LIMITE_PAGINACAO = int(VARIANTE["LIMITE_PAGINACAO"])
LIMITE_HORAS_ATIVIDADE = int(VARIANTE["HORAS_LIMITE_ATIVIDADE"]) * 100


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


def validar_horas_atividade(valor: int) -> int:
    if valor < 25 or valor > LIMITE_HORAS_ATIVIDADE or valor % 25 != 0:
        raise ValueError(
            f"Horas devem ser múltiplas de 25 entre 25 e {LIMITE_HORAS_ATIVIDADE}"
        )
    return valor


class ParceiroBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: str = Field(..., min_length=3, max_length=100)
    email: str = Field(..., min_length=5, max_length=254)
    cep: str = Field(..., pattern=r"^[0-9]{8}$")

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


class ParceiroPost(ParceiroBase):
    complemento: str | None = Field(default=None, max_length=120)


class ParceiroPut(ParceiroBase):
    complemento: str | None = Field(..., max_length=120)


class ParceiroPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ativo: StrictBool


class ProjetoEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    titulo: str = Field(..., min_length=3, max_length=120)
    descricao: str = Field(..., min_length=10, max_length=2000)
    parceiro_id: StrictInt = Field(..., ge=1)
    horas_previstas_centesimos: StrictInt = Field(..., ge=100, le=1_000_000)

    @field_validator("titulo")
    @classmethod
    def validar_titulo(cls, valor: str) -> str:
        limpo = valor.strip()
        if len(limpo) < 3 or len(limpo) > 120:
            raise ValueError("Título deve ter entre 3 e 120 caracteres úteis")
        return limpo

    @field_validator("descricao")
    @classmethod
    def validar_descricao(cls, valor: str) -> str:
        limpo = valor.strip()
        if len(limpo) < 10 or len(limpo) > 2000:
            raise ValueError("Descrição deve ter entre 10 e 2000 caracteres úteis")
        return limpo


class ProjetoStatusPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["rascunho", "ativo", "encerrado"]


class AtividadeEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    titulo: str = Field(..., min_length=3, max_length=120)
    inicio: str = Field(..., min_length=10, max_length=64)
    voluntario: str = Field(..., min_length=3, max_length=100)
    horas_previstas_centesimos: StrictInt

    @field_validator("titulo", "voluntario")
    @classmethod
    def validar_texto(cls, valor: str) -> str:
        limpo = valor.strip()
        if len(limpo) < 3:
            raise ValueError("Texto deve ter pelo menos 3 caracteres úteis")
        return limpo

    @field_validator("inicio")
    @classmethod
    def validar_inicio(cls, valor: str) -> str:
        return normalizar_instante_iso(valor)

    @field_validator("horas_previstas_centesimos")
    @classmethod
    def validar_horas(cls, valor: int) -> int:
        return validar_horas_atividade(valor)


class AtividadeStatusPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["planejada", "concluida", "cancelada"]
    horas_realizadas_centesimos: StrictInt | None = None

    @model_validator(mode="after")
    def validar_combinacao_status_horas(self):
        if self.status == "concluida":
            if self.horas_realizadas_centesimos is None:
                raise ValueError("horas_realizadas_centesimos é obrigatório ao concluir")
            validar_horas_atividade(self.horas_realizadas_centesimos)
        elif self.horas_realizadas_centesimos is not None:
            raise ValueError("horas_realizadas_centesimos só é aceito ao concluir")
        return self


def linha_para_parceiro(linha: sqlite3.Row) -> dict:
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


def linha_para_projeto(linha: sqlite3.Row) -> dict:
    return {
        "id": linha["id"],
        "titulo": linha["titulo"],
        "descricao": linha["descricao"],
        "parceiro_id": linha["parceiro_id"],
        "horas_previstas_centesimos": linha["horas_previstas_centesimos"],
        "status": linha["status"],
        "criado_em": linha["criado_em"],
        "atualizado_em": linha["atualizado_em"],
    }


def linha_para_atividade(linha: sqlite3.Row) -> dict:
    return {
        "id": linha["id"],
        "projeto_id": linha["projeto_id"],
        "titulo": linha["titulo"],
        "inicio": linha["inicio"],
        "voluntario": linha["voluntario"],
        "horas_previstas_centesimos": linha["horas_previstas_centesimos"],
        "horas_realizadas_centesimos": linha["horas_realizadas_centesimos"],
        "status": linha["status"],
        "criado_em": linha["criado_em"],
        "atualizado_em": linha["atualizado_em"],
    }


def linha_para_evento(linha: sqlite3.Row) -> dict:
    return {
        "id": linha["id"],
        "projeto_id": linha["projeto_id"],
        "tipo": linha["tipo"],
        "status": linha["status"],
        "tentativas": linha["tentativas"],
        "ultimo_erro": linha["ultimo_erro"],
        "proxima_tentativa_em": linha["proxima_tentativa_em"],
        "criado_em": linha["criado_em"],
        "atualizado_em": linha["atualizado_em"],
    }


def validar_parceiro_ativo(conn: sqlite3.Connection, parceiro_id: int, mensagem_inativo: str) -> None:
    parceiro = conn.execute(
        "SELECT id, ativo FROM parceiros WHERE id = ?", (parceiro_id,)
    ).fetchone()
    if not parceiro:
        raise ErroDominio(
            404,
            "parceiro_nao_encontrado",
            "Recurso não encontrado",
            f"O parceiro {parceiro_id} não existe.",
        )
    if not parceiro["ativo"]:
        raise ErroDominio(409, "parceiro_inativo", "Conflito de negócio", mensagem_inativo)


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

    return linha_para_parceiro(linha)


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

    return envelope_paginacao(
        [linha_para_parceiro(r) for r in linhas], pagina, tamanho, total
    )


@app.get("/parceiros/{id}")
def detalhar_parceiro(id: int = Path(..., ge=1)):
    with conexao_leitura() as conn:
        linha = conn.execute("SELECT * FROM parceiros WHERE id = ?", (id,)).fetchone()
    if not linha:
        raise ErroDominio(
            404, "parceiro_nao_encontrado", "Recurso não encontrado", f"O parceiro {id} não existe."
        )
    return linha_para_parceiro(linha)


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

    return linha_para_parceiro(linha)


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

    return linha_para_parceiro(linha)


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


@app.post("/projetos", status_code=201)
def criar_projeto(
    dados: ProjetoEntrada,
    request: Request,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=100),
):
    rota = f"{request.method} {request.url.path}"
    with transacao_escrita() as conn:
        def inserir_projeto(instante: str) -> dict:
            validar_parceiro_ativo(
                conn, dados.parceiro_id, "Parceiro inativo não pode receber novos projetos."
            )
            cursor = conn.execute(
                """
                INSERT INTO projetos
                    (parceiro_id, titulo, descricao, horas_previstas_centesimos, status, criado_em, atualizado_em)
                VALUES (?, ?, ?, ?, 'rascunho', ?, ?)
                """,
                (
                    dados.parceiro_id,
                    dados.titulo,
                    dados.descricao,
                    dados.horas_previstas_centesimos,
                    instante,
                    instante,
                ),
            )
            linha = conn.execute(
                "SELECT * FROM projetos WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
            return linha_para_projeto(linha)

        status_http, corpo = executar_operacao_idempotente(
            conn, rota, idempotency_key, dados.model_dump(), 201, inserir_projeto
        )
    return JSONResponse(status_code=status_http, content=corpo)


@app.get("/projetos")
def listar_projetos(
    pagina: int = Query(default=1, ge=1),
    tamanho: int = Query(default=LIMITE_PAGINACAO, ge=1, le=50),
    status: str | None = Query(default=None),
    parceiro_id: int | None = Query(default=None, ge=1),
):
    filtros = []
    parametros = []

    if status is not None:
        if status not in ("rascunho", "ativo", "encerrado"):
            raise ErroDominio(
                400,
                "parametro_invalido",
                "Parâmetro inválido",
                "O filtro status aceita somente rascunho, ativo ou encerrado.",
            )
        filtros.append("status = ?")
        parametros.append(status)

    if parceiro_id is not None:
        filtros.append("parceiro_id = ?")
        parametros.append(parceiro_id)

    clausula_where = f"WHERE {' AND '.join(filtros)}" if filtros else ""
    deslocamento = (pagina - 1) * tamanho

    with conexao_leitura() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) FROM projetos {clausula_where}", parametros
        ).fetchone()[0]
        linhas = conn.execute(
            f"SELECT * FROM projetos {clausula_where} ORDER BY id ASC LIMIT ? OFFSET ?",
            [*parametros, tamanho, deslocamento],
        ).fetchall()

    return envelope_paginacao([linha_para_projeto(r) for r in linhas], pagina, tamanho, total)


@app.get("/projetos/{id}")
def detalhar_projeto(id: int = Path(..., ge=1)):
    with conexao_leitura() as conn:
        linha = conn.execute("SELECT * FROM projetos WHERE id = ?", (id,)).fetchone()
    if not linha:
        raise ErroDominio(
            404, "projeto_nao_encontrado", "Recurso não encontrado", f"O projeto {id} não existe."
        )
    return linha_para_projeto(linha)


@app.put("/projetos/{id}")
def atualizar_projeto(dados: ProjetoEntrada, id: int = Path(..., ge=1)):
    instante = agora_iso()
    with transacao_escrita() as conn:
        atual = conn.execute("SELECT * FROM projetos WHERE id = ?", (id,)).fetchone()
        if not atual:
            raise ErroDominio(
                404, "projeto_nao_encontrado", "Recurso não encontrado", f"O projeto {id} não existe."
            )
        if atual["status"] != "rascunho":
            raise ErroDominio(
                409,
                "projeto_nao_editavel",
                "Conflito de negócio",
                "Somente projetos em rascunho podem ser editados.",
            )

        validar_parceiro_ativo(
            conn, dados.parceiro_id, "Parceiro inativo não pode ser vinculado ao projeto."
        )

        conn.execute(
            """
            UPDATE projetos
            SET titulo = ?, descricao = ?, parceiro_id = ?,
                horas_previstas_centesimos = ?, atualizado_em = ?
            WHERE id = ?
            """,
            (
                dados.titulo,
                dados.descricao,
                dados.parceiro_id,
                dados.horas_previstas_centesimos,
                instante,
                id,
            ),
        )
        linha = conn.execute("SELECT * FROM projetos WHERE id = ?", (id,)).fetchone()

    return linha_para_projeto(linha)


@app.patch("/projetos/{id}/status")
def alterar_status_projeto(dados: ProjetoStatusPatch, id: int = Path(..., ge=1)):
    instante = agora_iso()
    with transacao_escrita() as conn:
        atual = conn.execute("SELECT * FROM projetos WHERE id = ?", (id,)).fetchone()
        if not atual:
            raise ErroDominio(
                404, "projeto_nao_encontrado", "Recurso não encontrado", f"O projeto {id} não existe."
            )

        origem = atual["status"]
        destino = dados.status
        if (origem, destino) not in (("rascunho", "ativo"), ("ativo", "encerrado")):
            raise ErroDominio(
                409,
                "transicao_status_invalida",
                "Conflito de negócio",
                f"Transição de '{origem}' para '{destino}' não é permitida.",
            )

        if destino == "ativo":
            parceiro = conn.execute(
                "SELECT ativo FROM parceiros WHERE id = ?", (atual["parceiro_id"],)
            ).fetchone()
            if not parceiro or not parceiro["ativo"]:
                raise ErroDominio(
                    409,
                    "parceiro_inativo",
                    "Conflito de negócio",
                    "Não é possível ativar projeto de parceiro inativo.",
                )
            planejadas = conn.execute(
                "SELECT COUNT(*) FROM atividades WHERE projeto_id = ? AND status = 'planejada'",
                (id,),
            ).fetchone()[0]
            if planejadas == 0:
                raise ErroDominio(
                    409,
                    "projeto_sem_atividade_planejada",
                    "Conflito de negócio",
                    "Ativação exige pelo menos uma atividade planejada.",
                )

        if destino == "encerrado":
            pendentes = conn.execute(
                "SELECT COUNT(*) FROM atividades WHERE projeto_id = ? AND status = 'planejada'",
                (id,),
            ).fetchone()[0]
            if pendentes > 0:
                raise ErroDominio(
                    409,
                    "projeto_com_atividades_planejadas",
                    "Conflito de negócio",
                    "Encerramento exige que não existam atividades planejadas.",
                )

        conn.execute(
            "UPDATE projetos SET status = ?, atualizado_em = ? WHERE id = ?",
            (destino, instante, id),
        )
        linha = conn.execute("SELECT * FROM projetos WHERE id = ?", (id,)).fetchone()

    return linha_para_projeto(linha)


@app.delete("/projetos/{id}", status_code=204)
def remover_projeto(id: int = Path(..., ge=1)):
    with transacao_escrita() as conn:
        atual = conn.execute("SELECT id, status FROM projetos WHERE id = ?", (id,)).fetchone()
        if not atual:
            raise ErroDominio(
                404, "projeto_nao_encontrado", "Recurso não encontrado", f"O projeto {id} não existe."
            )
        if atual["status"] != "rascunho":
            raise ErroDominio(
                409,
                "projeto_nao_editavel",
                "Conflito de negócio",
                "Somente projetos em rascunho podem ser excluídos.",
            )
        qtd_atividades = conn.execute(
            "SELECT COUNT(*) FROM atividades WHERE projeto_id = ?", (id,)
        ).fetchone()[0]
        if qtd_atividades > 0:
            raise ErroDominio(
                409,
                "projeto_com_atividades",
                "Conflito de negócio",
                "Rascunho com atividades vinculadas não pode ser excluído.",
            )
        conn.execute("DELETE FROM projetos WHERE id = ?", (id,))
    return Response(status_code=204)


@app.get("/projetos/{id}/relatorio")
def relatorio_projeto(id: int = Path(..., ge=1)):
    with conexao_leitura() as conn:
        projeto = conn.execute(
            "SELECT id, status FROM projetos WHERE id = ?", (id,)
        ).fetchone()
        if not projeto:
            raise ErroDominio(
                404, "projeto_nao_encontrado", "Recurso não encontrado", f"O projeto {id} não existe."
            )
        linhas = conn.execute(
            "SELECT status, horas_previstas_centesimos, horas_realizadas_centesimos FROM atividades WHERE projeto_id = ?",
            (id,),
        ).fetchall()
    return consolidar_relatorio(projeto["id"], projeto["status"], linhas)


@app.get("/projetos/{id}/voluntarios")
def voluntarios_projeto(id: int = Path(..., ge=1)):
    with conexao_leitura() as conn:
        projeto = conn.execute("SELECT id FROM projetos WHERE id = ?", (id,)).fetchone()
        if not projeto:
            raise ErroDominio(
                404, "projeto_nao_encontrado", "Recurso não encontrado", f"O projeto {id} não existe."
            )
        linhas = conn.execute(
            "SELECT id, voluntario, status, horas_realizadas_centesimos FROM atividades WHERE projeto_id = ?",
            (id,),
        ).fetchall()
    return agregar_voluntarios(projeto["id"], linhas, LIMITE_VOLUNTARIOS)


@app.post("/projetos/{id}/atividades", status_code=201)
def criar_atividade(
    dados: AtividadeEntrada,
    request: Request,
    id: int = Path(..., ge=1),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=100),
):
    rota = f"{request.method} {request.url.path}"
    with transacao_escrita() as conn:
        def inserir_atividade(instante: str) -> dict:
            projeto = conn.execute(
                "SELECT id, status FROM projetos WHERE id = ?", (id,)
            ).fetchone()
            if not projeto:
                raise ErroDominio(
                    404,
                    "projeto_nao_encontrado",
                    "Recurso não encontrado",
                    f"O projeto {id} não existe.",
                )
            if projeto["status"] not in ("rascunho", "ativo"):
                raise ErroDominio(
                    409,
                    "projeto_nao_editavel",
                    "Conflito de negócio",
                    "Atividades só podem ser criadas em projetos em rascunho ou ativos.",
                )

            cursor = conn.execute(
                """
                INSERT INTO atividades
                    (projeto_id, titulo, inicio, voluntario, horas_previstas_centesimos,
                     horas_realizadas_centesimos, status, criado_em, atualizado_em)
                VALUES (?, ?, ?, ?, ?, NULL, 'planejada', ?, ?)
                """,
                (
                    id,
                    dados.titulo,
                    dados.inicio,
                    dados.voluntario,
                    dados.horas_previstas_centesimos,
                    instante,
                    instante,
                ),
            )
            linha = conn.execute(
                "SELECT * FROM atividades WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
            return linha_para_atividade(linha)

        status_http, corpo = executar_operacao_idempotente(
            conn, rota, idempotency_key, dados.model_dump(), 201, inserir_atividade
        )
    return JSONResponse(status_code=status_http, content=corpo)


@app.get("/atividades")
def listar_atividades(
    pagina: int = Query(default=1, ge=1),
    tamanho: int = Query(default=LIMITE_PAGINACAO, ge=1, le=50),
    projeto_id: int | None = Query(default=None, ge=1),
    status: str | None = Query(default=None),
    de: str | None = Query(default=None),
    ate: str | None = Query(default=None),
):
    filtros = []
    parametros = []

    if projeto_id is not None:
        filtros.append("projeto_id = ?")
        parametros.append(projeto_id)

    if status is not None:
        if status not in ("planejada", "concluida", "cancelada"):
            raise ErroDominio(
                400,
                "parametro_invalido",
                "Parâmetro inválido",
                "O filtro status aceita somente planejada, concluida ou cancelada.",
            )
        filtros.append("status = ?")
        parametros.append(status)

    de_iso = None
    ate_iso = None
    if de is not None:
        try:
            de_iso = normalizar_instante_iso(de, corrigir_espaco_query=True)
        except ValueError as erro:
            raise ErroDominio(
                400, "parametro_invalido", "Parâmetro inválido", "Filtro 'de' em formato inválido."
            ) from erro
        filtros.append("inicio >= ?")
        parametros.append(de_iso)

    if ate is not None:
        try:
            ate_iso = normalizar_instante_iso(ate, corrigir_espaco_query=True)
        except ValueError as erro:
            raise ErroDominio(
                400, "parametro_invalido", "Parâmetro inválido", "Filtro 'ate' em formato inválido."
            ) from erro
        filtros.append("inicio <= ?")
        parametros.append(ate_iso)

    if de_iso and ate_iso and de_iso > ate_iso:
        raise ErroDominio(
            400,
            "parametro_invalido",
            "Parâmetro inválido",
            "O parâmetro 'de' não pode ser posterior a 'ate'.",
        )

    clausula_where = f"WHERE {' AND '.join(filtros)}" if filtros else ""
    deslocamento = (pagina - 1) * tamanho

    with conexao_leitura() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) FROM atividades {clausula_where}", parametros
        ).fetchone()[0]
        linhas = conn.execute(
            f"SELECT * FROM atividades {clausula_where} ORDER BY inicio ASC, id ASC LIMIT ? OFFSET ?",
            [*parametros, tamanho, deslocamento],
        ).fetchall()

    return envelope_paginacao([linha_para_atividade(r) for r in linhas], pagina, tamanho, total)


@app.get("/atividades/{id}")
def detalhar_atividade(id: int = Path(..., ge=1)):
    with conexao_leitura() as conn:
        linha = conn.execute("SELECT * FROM atividades WHERE id = ?", (id,)).fetchone()
    if not linha:
        raise ErroDominio(
            404,
            "atividade_nao_encontrada",
            "Recurso não encontrado",
            f"A atividade {id} não existe.",
        )
    return linha_para_atividade(linha)


@app.put("/atividades/{id}")
def atualizar_atividade(dados: AtividadeEntrada, id: int = Path(..., ge=1)):
    instante = agora_iso()
    with transacao_escrita() as conn:
        atual = conn.execute("SELECT * FROM atividades WHERE id = ?", (id,)).fetchone()
        if not atual:
            raise ErroDominio(
                404,
                "atividade_nao_encontrada",
                "Recurso não encontrado",
                f"A atividade {id} não existe.",
            )
        if atual["status"] != "planejada":
            raise ErroDominio(
                409,
                "atividade_finalizada",
                "Conflito de negócio",
                "Atividade concluída ou cancelada não pode ser editada.",
            )

        conn.execute(
            """
            UPDATE atividades
            SET titulo = ?, inicio = ?, voluntario = ?,
                horas_previstas_centesimos = ?, atualizado_em = ?
            WHERE id = ?
            """,
            (
                dados.titulo,
                dados.inicio,
                dados.voluntario,
                dados.horas_previstas_centesimos,
                instante,
                id,
            ),
        )
        linha = conn.execute("SELECT * FROM atividades WHERE id = ?", (id,)).fetchone()

    return linha_para_atividade(linha)


@app.patch("/atividades/{id}/status")
def alterar_status_atividade(dados: AtividadeStatusPatch, id: int = Path(..., ge=1)):
    instante = agora_iso()
    with transacao_escrita() as conn:
        atual = conn.execute("SELECT * FROM atividades WHERE id = ?", (id,)).fetchone()
        if not atual:
            raise ErroDominio(
                404,
                "atividade_nao_encontrada",
                "Recurso não encontrado",
                f"A atividade {id} não existe.",
            )
        if atual["status"] != "planejada":
            raise ErroDominio(
                409,
                "atividade_finalizada",
                "Conflito de negócio",
                "Atividade em estado terminal não pode ser alterada.",
            )
        if dados.status == "planejada":
            raise ErroDominio(
                409,
                "transicao_status_invalida",
                "Conflito de negócio",
                "A atividade já está planejada.",
            )

        horas_realizadas = (
            dados.horas_realizadas_centesimos if dados.status == "concluida" else None
        )
        conn.execute(
            """
            UPDATE atividades
            SET status = ?, horas_realizadas_centesimos = ?, atualizado_em = ?
            WHERE id = ?
            """,
            (dados.status, horas_realizadas, instante, id),
        )
        linha = conn.execute("SELECT * FROM atividades WHERE id = ?", (id,)).fetchone()

    return linha_para_atividade(linha)


@app.delete("/atividades/{id}", status_code=204)
def remover_atividade(id: int = Path(..., ge=1)):
    with transacao_escrita() as conn:
        atual = conn.execute("SELECT id, status FROM atividades WHERE id = ?", (id,)).fetchone()
        if not atual:
            raise ErroDominio(
                404,
                "atividade_nao_encontrada",
                "Recurso não encontrado",
                f"A atividade {id} não existe.",
            )
        if atual["status"] != "planejada":
            raise ErroDominio(
                409,
                "atividade_finalizada",
                "Conflito de negócio",
                "Atividade concluída ou cancelada não pode ser excluída.",
            )
        conn.execute("DELETE FROM atividades WHERE id = ?", (id,))
    return Response(status_code=204)


@app.post("/projetos/{id}/publicacao", status_code=202)
async def publicar_projeto(
    request: Request,
    id: int = Path(..., ge=1),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=100),
):
    corpo_bruto = await request.body()
    payload_idem: dict = {"projeto_id": id}
    if corpo_bruto.strip():
        try:
            extra = json.loads(corpo_bruto)
        except ValueError as erro:
            raise ErroDominio(
                400, "json_invalido", "JSON inválido", "O corpo da requisição contém JSON malformado."
            ) from erro
        if not isinstance(extra, dict):
            raise ErroDominio(
                422, "validacao_falhou", "Erro de validação", "O corpo opcional deve ser um objeto JSON."
            )
        payload_idem["body"] = extra

    rota = f"{request.method} {request.url.path}"
    with transacao_escrita() as conn:
        def enfileirar_evento(instante: str) -> dict:
            projeto = conn.execute(
                "SELECT id, titulo, parceiro_id, status FROM projetos WHERE id = ?", (id,)
            ).fetchone()
            if not projeto:
                raise ErroDominio(
                    404,
                    "projeto_nao_encontrado",
                    "Recurso não encontrado",
                    f"O projeto {id} não existe.",
                )
            if projeto["status"] != "ativo":
                raise ErroDominio(
                    409,
                    "projeto_nao_publicavel",
                    "Conflito de negócio",
                    "Somente projetos ativos podem ser publicados.",
                )

            obter_config_webhook()

            evento_id = f"01J{uuid.uuid4().hex[:23].upper()}"
            evento_payload = {
                "id": evento_id,
                "tipo": "projeto.publicado",
                "ocorrido_em": instante,
                "projeto": {
                    "id": projeto["id"],
                    "titulo": projeto["titulo"],
                    "parceiro_id": projeto["parceiro_id"],
                },
            }
            conn.execute(
                """
                INSERT INTO outbox_eventos
                    (id, projeto_id, tipo, payload_json, status, tentativas,
                     ultimo_erro, proxima_tentativa_em, criado_em, atualizado_em)
                VALUES (?, ?, 'projeto.publicado', ?, 'pendente', 0, NULL, ?, ?, ?)
                """,
                (
                    evento_id,
                    projeto["id"],
                    json.dumps(evento_payload, separators=(",", ":"), ensure_ascii=False),
                    instante,
                    instante,
                    instante,
                ),
            )
            return {
                "evento_id": evento_id,
                "projeto_id": projeto["id"],
                "status": "pendente",
            }

        status_http, corpo = executar_operacao_idempotente(
            conn, rota, idempotency_key, payload_idem, 202, enfileirar_evento
        )
    return JSONResponse(status_code=status_http, content=corpo)


@app.get("/integracoes/eventos/{evento_id}")
def consultar_evento_integracao(evento_id: str = Path(..., min_length=3, max_length=64)):
    with conexao_leitura() as conn:
        linha = conn.execute(
            "SELECT * FROM outbox_eventos WHERE id = ?", (evento_id,)
        ).fetchone()
    if not linha:
        raise ErroDominio(
            404,
            "evento_nao_encontrado",
            "Recurso não encontrado",
            f"O evento {evento_id} não existe.",
        )
    return linha_para_evento(linha)