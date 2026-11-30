"""
Estado do robô por admissão e por etapa, num SQLite em saida/estado.db.
É o que permite retomar do ponto em que parou e nunca repetir o que já deu certo.

Proteção de dados: o CPF não é guardado. A chave de cada registro é um HMAC-SHA256 do CPF com
um segredo do .env; sem o segredo, não dá para descobrir o CPF testando todas as combinações
(que seriam poucas: um CPF tem só 9 dígitos livres). A senha temporária nunca é gravada.
"""
import hashlib
import hmac
import sqlite3
from dataclasses import dataclass, fields
from datetime import datetime, timezone
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS admissoes (
    chave                  TEXT PRIMARY KEY,
    linha                  INTEGER NOT NULL,
    status                 TEXT NOT NULL DEFAULT 'pendente',
    login                  TEXT,
    email_corporativo      TEXT,
    criando_conta          INTEGER NOT NULL DEFAULT 0,  -- marcado ANTES de enviar o cadastro
    conta_criada_pelo_robo INTEGER NOT NULL DEFAULT 0,
    contrato               TEXT,
    boas_vindas_em         TEXT,
    credenciais_em         TEXT,
    ultimo_erro            TEXT,
    atualizado_em          TEXT NOT NULL,
    nome                   TEXT,
    cpf_mascarado          TEXT
);

-- Histórico: cada execução e o resultado de cada linha nela (inclusive rejeitadas).
CREATE TABLE IF NOT EXISTS execucoes (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    iniciada_em   TEXT NOT NULL,
    terminada_em  TEXT,
    planilha      TEXT NOT NULL,
    concluidas    INTEGER NOT NULL DEFAULT 0,
    atencao       INTEGER NOT NULL DEFAULT 0,
    rejeitadas    INTEGER NOT NULL DEFAULT 0,
    falhas        INTEGER NOT NULL DEFAULT 0,
    interrompida  INTEGER NOT NULL DEFAULT 0,
    relatorio     TEXT
);
CREATE TABLE IF NOT EXISTS resultados (
    execucao_id   INTEGER NOT NULL REFERENCES execucoes(id),
    linha         INTEGER NOT NULL,
    nome          TEXT NOT NULL,
    cpf_mascarado TEXT NOT NULL,
    status        TEXT NOT NULL,
    etapa         TEXT,
    detalhe       TEXT,
    login         TEXT
);
"""

# Colunas acrescentadas depois da primeira versão: estados antigos ganham as colunas sem perder dados.
COLUNAS_NOVAS = {"admissoes": [("nome", "TEXT"), ("cpf_mascarado", "TEXT")]}


@dataclass
class Registro:
    chave: str
    linha: int
    status: str = "pendente"
    login: str | None = None
    email_corporativo: str | None = None
    criando_conta: int = 0
    conta_criada_pelo_robo: int = 0
    contrato: str | None = None
    boas_vindas_em: str | None = None
    credenciais_em: str | None = None
    ultimo_erro: str | None = None
    atualizado_em: str = ""
    nome: str | None = None
    cpf_mascarado: str | None = None


class Estado:
    def __init__(self, caminho: Path, segredo: str):
        if not segredo:
            raise ValueError("Segredo do estado ausente (ROBO_SEGREDO_ESTADO no .env).")
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self._segredo = segredo.encode()
        self._con = sqlite3.connect(caminho)
        self._con.row_factory = sqlite3.Row
        self._migrar()
        self._con.executescript(ESQUEMA)

    def _migrar(self) -> None:
        for tabela, colunas in COLUNAS_NOVAS.items():
            existentes = {c[1] for c in self._con.execute(f"PRAGMA table_info({tabela})")}
            if not existentes:
                continue  # tabela ainda não existe: o ESQUEMA cria já completa
            for nome, tipo in colunas:
                if nome not in existentes:
                    self._con.execute(f"ALTER TABLE {tabela} ADD COLUMN {nome} {tipo}")
        self._con.commit()

    def chave(self, cpf_digitos: str) -> str:
        return hmac.new(self._segredo, cpf_digitos.encode(), hashlib.sha256).hexdigest()

    def obter(self, cpf_digitos: str, linha: int) -> Registro:
        linha_db = self._con.execute("SELECT * FROM admissoes WHERE chave = ?", (self.chave(cpf_digitos),)).fetchone()
        return Registro(**dict(linha_db)) if linha_db else Registro(chave=self.chave(cpf_digitos), linha=linha)

    def salvar(self, registro: Registro) -> None:
        """Grava na hora (commit a cada etapa): uma interrupção nunca perde o que já foi feito."""
        registro.atualizado_em = agora()
        colunas = [f.name for f in fields(Registro)]
        self._con.execute(
            f"INSERT OR REPLACE INTO admissoes ({', '.join(colunas)}) VALUES ({', '.join('?' * len(colunas))})",
            [getattr(registro, c) for c in colunas],
        )
        self._con.commit()

    # ---------- histórico de execuções ----------

    def iniciar_execucao(self, planilha: str) -> int:
        cursor = self._con.execute("INSERT INTO execucoes (iniciada_em, planilha) VALUES (?, ?)", (agora(), planilha))
        self._con.commit()
        return cursor.lastrowid

    def finalizar_execucao(self, execucao_id: int, resultados, interrompida: bool, relatorio: str | None) -> None:
        contagem = {s: sum(1 for r in resultados if r.status == s) for s in ("concluída", "atenção", "rejeitada", "falhou")}
        self._con.execute(
            "UPDATE execucoes SET terminada_em = ?, concluidas = ?, atencao = ?, rejeitadas = ?, falhas = ?, "
            "interrompida = ?, relatorio = ? WHERE id = ?",
            (agora(), contagem["concluída"], contagem["atenção"], contagem["rejeitada"], contagem["falhou"],
             int(interrompida), relatorio, execucao_id),
        )
        self._con.executemany(
            "INSERT INTO resultados (execucao_id, linha, nome, cpf_mascarado, status, etapa, detalhe, login) VALUES (?,?,?,?,?,?,?,?)",
            [(execucao_id, r.linha, r.nome, r.cpf, r.status, r.etapa, r.detalhe, r.login) for r in resultados],
        )
        self._con.commit()

    def execucoes(self, limite: int = 50) -> list[sqlite3.Row]:
        return self._con.execute("SELECT * FROM execucoes ORDER BY id DESC LIMIT ?", (limite,)).fetchall()

    def execucao(self, execucao_id: int) -> sqlite3.Row | None:
        return self._con.execute("SELECT * FROM execucoes WHERE id = ?", (execucao_id,)).fetchone()

    def resultados_da_execucao(self, execucao_id: int) -> list[sqlite3.Row]:
        return self._con.execute("SELECT * FROM resultados WHERE execucao_id = ? ORDER BY linha", (execucao_id,)).fetchall()

    def admissoes(self) -> list[sqlite3.Row]:
        return self._con.execute("SELECT * FROM admissoes ORDER BY linha").fetchall()

    def fechar(self) -> None:
        self._con.close()


def agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
