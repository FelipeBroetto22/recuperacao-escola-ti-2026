from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from typing import Callable
import unicodedata

PADRAO_EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")


class ErroDominio(Exception):
    def __init__(self, status: int, code: str, title: str, detail: str, slug: str | None = None):
        super().__init__(detail)
        self.status = status
        self.code = code
        self.title = title
        self.detail = detail
        self.slug = slug or code.replace("_", "-")


def carregar_variante() -> dict:
    caminho = Path(__file__).resolve().parent.parent / "variante" / "params.json"
    padrao = {
        "PORTA_API": 8109,
        "LIMITE_PAGINACAO": 10,
        "HORAS_LIMITE_ATIVIDADE": 8,
        "TENTATIVAS_WEBHOOK": 3,
    }
    if caminho.exists():
        with open(caminho, encoding="utf-8") as f:
            dados = json.load(f)
            padrao.update(dados)
    return padrao


def carregar_limite_voluntarios() -> int:
    caminho = Path(__file__).resolve().parent.parent / "variante" / "te.json"
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)["limite_voluntarios"]


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalizar_instante_iso(valor: str, corrigir_espaco_query: bool = False) -> str:
    limpo = valor.strip()
    if corrigir_espaco_query:
        limpo = re.sub(r" (\d{2}:\d{2})$", r"+\1", limpo)
    if "T" not in limpo.upper():
        raise ValueError("Data/hora deve estar em ISO-8601 completo com horário e offset")
    dt = datetime.fromisoformat(limpo)
    if dt.tzinfo is None:
        raise ValueError("Data/hora deve possuir offset explícito")
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def expira_idempotencia_iso(horas: int = 24) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=horas)).isoformat(timespec="seconds")


def hash_payload_canonico(payload: dict) -> str:
    serializado = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(serializado.encode("utf-8")).hexdigest()


def validar_chave_idempotencia(valor: str) -> str:
    limpo = valor.strip()
    if len(limpo) < 8 or len(limpo) > 100:
        raise ErroDominio(
            422,
            "idempotency_key_invalida",
            "Chave de idempotência inválida",
            "O cabeçalho Idempotency-Key deve ter entre 8 e 100 caracteres.",
        )
    return limpo


def executar_operacao_idempotente(
    conn: sqlite3.Connection,
    rota: str,
    chave_bruta: str,
    payload: dict,
    status_sucesso: int,
    acao: Callable[[str], dict],
) -> tuple[int, dict]:
    chave = validar_chave_idempotencia(chave_bruta)
    payload_hash = hash_payload_canonico(payload)
    instante = agora_iso()

    conn.execute(
        "DELETE FROM idempotencia WHERE rota = ? AND chave = ? AND expira_em <= ?",
        (rota, chave, instante),
    )
    salvo = conn.execute(
        "SELECT payload_hash, status_http, corpo_json FROM idempotencia WHERE rota = ? AND chave = ?",
        (rota, chave),
    ).fetchone()
    if salvo:
        if salvo["payload_hash"] != payload_hash:
            raise ErroDominio(
                409,
                "idempotencia_conflito",
                "Conflito de idempotência",
                "A chave Idempotency-Key já foi utilizada com payload diferente nesta rota.",
            )
        return int(salvo["status_http"]), json.loads(salvo["corpo_json"])

    corpo = acao(instante)
    conn.execute(
        """
        INSERT INTO idempotencia
            (rota, chave, payload_hash, estado, status_http, corpo_json, criado_em, expira_em)
        VALUES (?, ?, ?, 'concluido', ?, ?, ?, ?)
        """,
        (
            rota,
            chave,
            payload_hash,
            status_sucesso,
            json.dumps(corpo, ensure_ascii=False),
            instante,
            expira_idempotencia_iso(),
        ),
    )
    return status_sucesso, corpo


def normalizar_email(valor: str) -> str:
    limpo = valor.strip().lower()
    if len(limpo) > 254 or not PADRAO_EMAIL.match(limpo):
        raise ValueError("E-mail em formato invalido")
    return limpo


def envelope_paginacao(dados: list[dict], pagina: int, tamanho: int, total: int) -> dict:
    total_paginas = (total + tamanho - 1) // tamanho if total > 0 else 0
    return {
        "dados": dados,
        "paginacao": {
            "pagina": pagina,
            "tamanho": tamanho,
            "total": total,
            "total_paginas": total_paginas,
        },
    }


def percentual_half_up(realizadas: int, previstas: int) -> str:
    if previstas == 0:
        return "0.00"
    valor = (Decimal(realizadas) * Decimal(100)) / Decimal(previstas)
    return str(valor.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def consolidar_relatorio(projeto_id: int, status_projeto: str, atividades) -> dict:
    planejadas = 0
    concluidas = 0
    canceladas = 0
    horas_previstas = 0
    horas_realizadas = 0

    for item in atividades:
        st = item["status"]
        if st == "planejada":
            planejadas += 1
            horas_previstas += item["horas_previstas_centesimos"]
        elif st == "concluida":
            concluidas += 1
            horas_previstas += item["horas_previstas_centesimos"]
            horas_realizadas += item["horas_realizadas_centesimos"] or 0
        elif st == "cancelada":
            canceladas += 1

    return {
        "projeto_id": projeto_id,
        "status": status_projeto,
        "atividades_planejadas": planejadas,
        "atividades_concluidas": concluidas,
        "atividades_canceladas": canceladas,
        "horas_previstas_centesimos": horas_previstas,
        "horas_realizadas_centesimos": horas_realizadas,
        "percentual_conclusao": percentual_half_up(horas_realizadas, horas_previstas),
    }


def chave_voluntario(nome: str) -> str:
    """Chave de agrupamento e ordenação: ignora espaços sobrando, acentos e caixa."""
    decomposto = unicodedata.normalize("NFKD", " ".join(nome.split()).casefold())
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def agregar_voluntarios(projeto_id: int, atividades, limite: int) -> dict:
    grupos: dict[str, dict] = {}
    # menor id primeiro: a grafia exibida é a primeira cadastrada
    for atividade in sorted(atividades, key=lambda a: a["id"]):
        if atividade["status"] != "concluida":
            continue
        grupo = grupos.setdefault(
            chave_voluntario(atividade["voluntario"]),
            {
                "voluntario": " ".join(atividade["voluntario"].split()),
                "atividades_concluidas": 0,
                "horas_realizadas_centesimos": 0,
            },
        )
        grupo["atividades_concluidas"] += 1
        grupo["horas_realizadas_centesimos"] += atividade["horas_realizadas_centesimos"]

    ordenados = sorted(
        grupos.items(), key=lambda par: (-par[1]["horas_realizadas_centesimos"], par[0])
    )
    return {"projeto_id": projeto_id, "voluntarios": [grupo for _, grupo in ordenados[:limite]]}
