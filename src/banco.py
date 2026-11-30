from contextlib import contextmanager
import os
import sqlite3

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS parceiros (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    cep TEXT NOT NULL,
    logradouro TEXT NOT NULL,
    bairro TEXT NOT NULL,
    cidade TEXT NOT NULL,
    uf TEXT NOT NULL,
    complemento TEXT,
    ativo INTEGER NOT NULL DEFAULT 1,
    criado_em TEXT NOT NULL,
    atualizado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS projetos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    parceiro_id INTEGER NOT NULL REFERENCES parceiros(id) ON DELETE RESTRICT,
    titulo TEXT NOT NULL,
    descricao TEXT NOT NULL,
    horas_previstas_centesimos INTEGER NOT NULL,
    status TEXT NOT NULL,
    criado_em TEXT NOT NULL,
    atualizado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS atividades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    projeto_id INTEGER NOT NULL REFERENCES projetos(id) ON DELETE RESTRICT,
    titulo TEXT NOT NULL,
    inicio TEXT NOT NULL,
    voluntario TEXT NOT NULL,
    horas_previstas_centesimos INTEGER NOT NULL,
    horas_realizadas_centesimos INTEGER,
    status TEXT NOT NULL,
    criado_em TEXT NOT NULL,
    atualizado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS outbox_eventos (
    id TEXT PRIMARY KEY,
    projeto_id INTEGER NOT NULL REFERENCES projetos(id) ON DELETE RESTRICT,
    tipo TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    status TEXT NOT NULL,
    tentativas INTEGER NOT NULL DEFAULT 0,
    ultimo_erro TEXT,
    proxima_tentativa_em TEXT,
    criado_em TEXT NOT NULL,
    atualizado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS idempotencia (
    rota TEXT NOT NULL,
    chave TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    estado TEXT NOT NULL,
    status_http INTEGER,
    corpo_json TEXT,
    criado_em TEXT NOT NULL,
    expira_em TEXT NOT NULL,
    PRIMARY KEY (rota, chave)
);
"""

_bancos_prontos: set[str] = set()


def caminho_banco() -> str:
    return os.environ.get("DATABASE_PATH", "./conecta.db")


def inicializar_banco(caminho: str | None = None) -> str:
    alvo = os.path.abspath(caminho or caminho_banco())
    pasta = os.path.dirname(alvo)
    if pasta:
        os.makedirs(pasta, exist_ok=True)
    conn = sqlite3.connect(alvo, timeout=5.0, isolation_level=None)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA_SQL)
        _bancos_prontos.add(alvo)
    finally:
        conn.close()
    return alvo


def conectar_banco() -> sqlite3.Connection:
    alvo = os.path.abspath(caminho_banco())
    if alvo not in _bancos_prontos or not os.path.exists(alvo) or os.path.getsize(alvo) == 0:
        inicializar_banco(alvo)
    conn = sqlite3.connect(alvo, timeout=5.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.create_function("minusculo", 1, lambda s: s.lower() if isinstance(s, str) else "")
    return conn


@contextmanager
def conexao_leitura():
    conn = conectar_banco()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transacao_escrita():
    conn = conectar_banco()
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    destino = inicializar_banco()
    print(f"Banco inicializado em: {destino}")