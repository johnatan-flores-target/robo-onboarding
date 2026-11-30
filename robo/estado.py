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
    atualizado_em          TEXT NOT NULL
);
"""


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


class Estado:
    def __init__(self, caminho: Path, segredo: str):
        if not segredo:
            raise ValueError("Segredo do estado ausente (ROBO_SEGREDO_ESTADO no .env).")
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self._segredo = segredo.encode()
        self._con = sqlite3.connect(caminho)
        self._con.row_factory = sqlite3.Row
        self._con.executescript(ESQUEMA)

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

    def fechar(self) -> None:
        self._con.close()


def agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
