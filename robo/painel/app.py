"""
Painel de acompanhamento do robô (somente leitura): situação de cada admissão e histórico de
execuções, a partir de saida/estado.db. Não altera nada: o painel só observa.
"""
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates

from ..estado import Estado
from ..relatorio import CORES, o_que_fazer

FUSO = ZoneInfo("America/Sao_Paulo")
PASTA = Path(__file__).resolve().parent


def hora_local(iso: str | None) -> str:
    if not iso:
        return ""
    return datetime.fromisoformat(iso).astimezone(FUSO).strftime("%d/%m %H:%M")


def duracao(inicio: str | None, fim: str | None) -> str:
    if not inicio or not fim:
        return "em andamento"
    segundos = int((datetime.fromisoformat(fim) - datetime.fromisoformat(inicio)).total_seconds())
    return f"{segundos // 60}min {segundos % 60}s" if segundos >= 60 else f"{segundos}s"


def criar_painel(caminho_estado: Path, segredo: str, pasta_relatorios: Path) -> FastAPI:
    app = FastAPI(title="Painel do Robô de Onboarding", docs_url=None, redoc_url=None, openapi_url=None)
    templates = Jinja2Templates(directory=PASTA / "templates")
    templates.env.filters["hora"] = hora_local
    templates.env.globals.update(duracao=duracao, cores=CORES, o_que_fazer=o_que_fazer)

    def abrir() -> Estado:
        # Uma conexão por requisição: o SQLite não compartilha conexões entre threads.
        if not caminho_estado.exists():
            raise HTTPException(404, "O robô ainda não rodou: não há estado para mostrar.")
        return Estado(caminho_estado, segredo)

    @app.get("/", response_class=HTMLResponse)
    def inicio(request: Request):
        if not caminho_estado.exists():
            return templates.TemplateResponse(request, "vazio.html")
        estado = abrir()
        try:
            execucoes = estado.execucoes()
            return templates.TemplateResponse(request, "inicio.html", {
                "ultima": execucoes[0] if execucoes else None,
                "execucoes": execucoes,
                "admissoes": estado.admissoes(),
            })
        finally:
            estado.fechar()

    @app.get("/execucoes/{execucao_id}", response_class=HTMLResponse)
    def detalhe(request: Request, execucao_id: int):
        estado = abrir()
        try:
            execucao = estado.execucao(execucao_id)
            if execucao is None:
                raise HTTPException(404, "Execução não encontrada.")
            return templates.TemplateResponse(request, "execucao.html", {
                "execucao": execucao, "resultados": estado.resultados_da_execucao(execucao_id),
            })
        finally:
            estado.fechar()

    @app.get("/execucoes/{execucao_id}/relatorio")
    def baixar_relatorio(execucao_id: int):
        estado = abrir()
        try:
            execucao = estado.execucao(execucao_id)
        finally:
            estado.fechar()
        if execucao is None or not execucao["relatorio"]:
            raise HTTPException(404, "Relatório não encontrado.")
        caminho = Path(execucao["relatorio"]).resolve()
        # Só entrega arquivos de dentro da pasta de relatórios (o caminho vem do banco; não confia nele).
        if pasta_relatorios.resolve() not in caminho.parents or not caminho.exists():
            raise HTTPException(404, "Relatório não encontrado.")
        return FileResponse(caminho, filename=caminho.name,
                            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    return app
