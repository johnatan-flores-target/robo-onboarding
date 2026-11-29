"""Banco SQLite do portal simulado. Simples de propósito: o foco do projeto é o robô."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

CAMINHO_PADRAO = Path(__file__).resolve().parent.parent / "dados" / "portal.db"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS contas (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    nome          TEXT NOT NULL,
    cpf           TEXT NOT NULL UNIQUE,   -- só dígitos
    login         TEXT NOT NULL UNIQUE,
    email         TEXT NOT NULL UNIQUE,
    departamento  TEXT NOT NULL,
    cargo         TEXT NOT NULL,
    gestor_email  TEXT NOT NULL,
    senha_hash    TEXT NOT NULL,
    criada_em     TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


@contextmanager
def conectar(caminho: Path):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(caminho)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(ESQUEMA)
        yield con
        con.commit()
    finally:
        con.close()
