"""Configuração do robô, lida do ambiente (com o .env do projeto como fonte padrão)."""
import os
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def carregar_env(caminho: Path = RAIZ / ".env") -> None:
    """Lê CHAVE=valor do .env sem sobrescrever o que já está no ambiente (dispensa dependência extra)."""
    if not caminho.exists():
        return
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        os.environ.setdefault(chave.strip(), valor.strip())


@dataclass(frozen=True)
class Config:
    portal_url: str
    portal_usuario: str
    portal_senha: str
    smtp_host: str
    smtp_porta: int
    remetente: str
    pasta_saida: Path
    segredo_estado: str
    tentativas: int = 4
    espera_inicial: float = 1.0

    @classmethod
    def do_ambiente(cls, pasta_saida: Path | None = None) -> "Config":
        carregar_env()
        faltando = [v for v in ("PORTAL_USUARIO", "PORTAL_SENHA", "ROBO_SEGREDO_ESTADO") if not os.environ.get(v)]
        if faltando:
            raise SystemExit(f"Defina {', '.join(faltando)} (o scripts/setup-dev.sh gera no .env).")
        return cls(
            portal_url=os.environ.get("PORTAL_URL", "http://localhost:8000").rstrip("/"),
            portal_usuario=os.environ["PORTAL_USUARIO"],
            portal_senha=os.environ["PORTAL_SENHA"],
            smtp_host=os.environ.get("SMTP_HOST", "localhost"),
            smtp_porta=int(os.environ.get("SMTP_PORTA", "1025")),
            remetente=os.environ.get("ROBO_REMETENTE", "rh@nimbus.local"),
            pasta_saida=pasta_saida or RAIZ / "saida",
            segredo_estado=os.environ["ROBO_SEGREDO_ESTADO"],
            tentativas=int(os.environ.get("ROBO_TENTATIVAS", "4")),
            espera_inicial=float(os.environ.get("ROBO_ESPERA_INICIAL", "1")),
        )
