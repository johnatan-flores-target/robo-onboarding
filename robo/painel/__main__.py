"""Sobe o painel em http://localhost:8001 (somente leitura). Uso: python -m robo.painel"""
import uvicorn

from ..config import Config
from .app import criar_painel

if __name__ == "__main__":
    config = Config.do_ambiente()
    app = criar_painel(config.pasta_saida / "estado.db", config.segredo_estado, config.pasta_saida / "relatorios")
    print("Painel em http://localhost:8001 (no Codespace, abra a porta 8001 pela aba Portas).")
    # 127.0.0.1: acessível só de dentro do ambiente (o Codespace encaminha a porta com login do GitHub).
    uvicorn.run(app, host="127.0.0.1", port=8001, log_level="warning")
