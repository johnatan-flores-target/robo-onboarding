"""
Portal de Identidade (simulado): o sistema corporativo onde o RH cria as contas dos novos
funcionários. Não tem API de propósito, como muitos sistemas legados: o robô precisa operá-lo
pela interface, igual a uma pessoa.

Configuração por variáveis de ambiente:
  PORTAL_USUARIO / PORTAL_SENHA   credenciais do operador (obrigatórias)
  PORTAL_SEGREDO_SESSAO           chave que assina o cookie de sessão (obrigatória)
  PORTAL_FALHA_PERCENTUAL         0 a 1: chance de o cadastro falhar com 503 (simula instabilidade)
  PORTAL_LENTIDAO_MS              atraso máximo aleatório por requisição (simula lentidão)
  PORTAL_FALHA_SEMENTE            opcional: torna a sequência de falhas reproduzível (usado nos testes)
  PORTAL_BANCO                    caminho do SQLite (padrão: dados/portal.db)
"""
import os
import random
import re
import secrets
import time
import unicodedata
from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from .banco import CAMINHO_PADRAO, conectar
from .seguranca import comparar_seguro, gerar_senha_temporaria, hash_senha

DEPARTAMENTOS = ["Comercial", "Financeiro", "Marketing", "Operações", "Recursos Humanos", "Tecnologia"]
DOMINIO = "nimbus.local"
PASTA = Path(__file__).resolve().parent


def _obrigatoria(nome: str) -> str:
    valor = os.environ.get(nome)
    if not valor:
        raise RuntimeError(f"Defina a variável de ambiente {nome} (o scripts/setup-dev.sh gera no .env).")
    return valor


def criar_app() -> FastAPI:
    usuario = _obrigatoria("PORTAL_USUARIO")
    senha = _obrigatoria("PORTAL_SENHA")
    segredo = _obrigatoria("PORTAL_SEGREDO_SESSAO")
    falha = float(os.environ.get("PORTAL_FALHA_PERCENTUAL", "0"))
    lentidao_ms = int(os.environ.get("PORTAL_LENTIDAO_MS", "0"))
    banco = Path(os.environ.get("PORTAL_BANCO", CAMINHO_PADRAO))
    semente = os.environ.get("PORTAL_FALHA_SEMENTE")
    sorteio = random.Random(int(semente)) if semente else random.Random()

    app = FastAPI(title="Portal de Identidade (simulado)", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(SessionMiddleware, secret_key=segredo, same_site="strict", https_only=False, max_age=8 * 3600)
    app.mount("/static", StaticFiles(directory=PASTA / "static"), name="static")
    templates = Jinja2Templates(directory=PASTA / "templates")

    @app.middleware("http")
    async def simular_lentidao(request: Request, call_next):
        if lentidao_ms and not request.url.path.startswith("/static"):
            time.sleep(sorteio.uniform(0, lentidao_ms) / 1000)
        return await call_next(request)

    def logado(request: Request) -> bool:
        return request.session.get("usuario") == usuario

    def token_csrf(request: Request) -> str:
        if "csrf" not in request.session:
            request.session["csrf"] = secrets.token_urlsafe(24)
        return request.session["csrf"]

    def csrf_valido(request: Request, recebido: str) -> bool:
        esperado = request.session.get("csrf", "")
        return bool(esperado) and comparar_seguro(esperado, recebido)

    def pagina(request: Request, nome: str, status: int = 200, **contexto):
        return templates.TemplateResponse(request, nome, {"csrf": token_csrf(request), **contexto}, status_code=status)

    # ---------- autenticação ----------

    @app.get("/", include_in_schema=False)
    def inicio(request: Request):
        return RedirectResponse("/contas" if logado(request) else "/login", status_code=303)

    @app.get("/login", response_class=HTMLResponse)
    def tela_login(request: Request):
        return pagina(request, "login.html")

    @app.post("/login")
    def entrar(request: Request, usuario_form: str = Form(alias="usuario"), senha_form: str = Form(alias="senha"), csrf: str = Form("")):
        if not csrf_valido(request, csrf):
            return pagina(request, "login.html", 400, erro="Sessão expirada. Tente de novo.")
        if comparar_seguro(usuario_form, usuario) and comparar_seguro(senha_form, senha):
            request.session.clear()
            request.session["usuario"] = usuario
            return RedirectResponse("/contas", status_code=303)
        return pagina(request, "login.html", 401, erro="Usuário ou senha inválidos.")

    @app.post("/sair")
    def sair(request: Request):
        request.session.clear()
        return RedirectResponse("/login", status_code=303)

    # ---------- contas ----------

    @app.get("/contas", response_class=HTMLResponse)
    def listar(request: Request, cpf: str = ""):
        if not logado(request):
            return RedirectResponse("/login", status_code=303)
        digitos = re.sub(r"\D", "", cpf)
        with conectar(banco) as con:
            if digitos:
                contas = con.execute("SELECT * FROM contas WHERE cpf = ? ORDER BY id DESC", (digitos,)).fetchall()
            else:
                contas = con.execute("SELECT * FROM contas ORDER BY id DESC LIMIT 100").fetchall()
        return pagina(request, "contas.html", contas=contas, busca=cpf)

    @app.get("/contas/nova", response_class=HTMLResponse)
    def tela_nova(request: Request):
        if not logado(request):
            return RedirectResponse("/login", status_code=303)
        return pagina(request, "nova.html", departamentos=DEPARTAMENTOS, valores={})

    @app.post("/contas")
    def criar(
        request: Request,
        nome: str = Form(...), cpf: str = Form(...), departamento: str = Form(...),
        cargo: str = Form(...), gestor_email: str = Form(...), csrf: str = Form(""),
    ):
        if not logado(request):
            return RedirectResponse("/login", status_code=303)
        valores = {"nome": nome, "cpf": cpf, "departamento": departamento, "cargo": cargo, "gestor_email": gestor_email}
        if not csrf_valido(request, csrf):
            return pagina(request, "nova.html", 400, departamentos=DEPARTAMENTOS, valores=valores, erro="Sessão expirada. Tente de novo.")

        # Instabilidade simulada: o robô precisa saber lidar com ela.
        if falha and sorteio.random() < falha:
            return pagina(request, "indisponivel.html", 503)

        digitos = re.sub(r"\D", "", cpf)
        erros = []
        if len(nome.strip()) < 5:
            erros.append("Informe o nome completo.")
        if len(digitos) != 11:
            erros.append("CPF deve ter 11 dígitos.")
        if departamento not in DEPARTAMENTOS:
            erros.append("Departamento inválido.")
        if not cargo.strip():
            erros.append("Informe o cargo.")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", gestor_email.strip()):
            erros.append("E-mail do gestor inválido.")
        if erros:
            return pagina(request, "nova.html", 422, departamentos=DEPARTAMENTOS, valores=valores, erro=" ".join(erros))

        with conectar(banco) as con:
            existente = con.execute("SELECT id FROM contas WHERE cpf = ?", (digitos,)).fetchone()
            if existente:
                return pagina(request, "duplicada.html", 409, conta_id=existente["id"])
            login = _login_disponivel(con, nome)
            senha_temp = gerar_senha_temporaria()
            cursor = con.execute(
                "INSERT INTO contas (nome, cpf, login, email, departamento, cargo, gestor_email, senha_hash) VALUES (?,?,?,?,?,?,?,?)",
                (nome.strip(), digitos, login, f"{login}@{DOMINIO}", departamento, cargo.strip(), gestor_email.strip().lower(), hash_senha(senha_temp)),
            )
            conta_id = cursor.lastrowid
        # A senha temporária aparece uma única vez, como nos sistemas reais.
        request.session["senha_recem_criada"] = {"conta": conta_id, "senha": senha_temp}
        return RedirectResponse(f"/contas/{conta_id}", status_code=303)

    @app.post("/contas/{conta_id}/nova-senha")
    def nova_senha(request: Request, conta_id: int, csrf: str = Form("")):
        """Gera uma nova senha temporária (a anterior deixa de valer). Exibida uma única vez."""
        if not logado(request):
            return RedirectResponse("/login", status_code=303)
        if not csrf_valido(request, csrf):
            return RedirectResponse(f"/contas/{conta_id}", status_code=303)
        if falha and sorteio.random() < falha:
            return pagina(request, "indisponivel.html", 503)
        senha_temp = gerar_senha_temporaria()
        with conectar(banco) as con:
            alteradas = con.execute("UPDATE contas SET senha_hash = ? WHERE id = ?", (hash_senha(senha_temp), conta_id)).rowcount
        if not alteradas:
            return pagina(request, "nao_encontrada.html", 404)
        request.session["senha_recem_criada"] = {"conta": conta_id, "senha": senha_temp, "nova": True}
        return RedirectResponse(f"/contas/{conta_id}", status_code=303)

    @app.get("/contas/{conta_id}", response_class=HTMLResponse)
    def detalhe(request: Request, conta_id: int):
        if not logado(request):
            return RedirectResponse("/login", status_code=303)
        with conectar(banco) as con:
            conta = con.execute("SELECT * FROM contas WHERE id = ?", (conta_id,)).fetchone()
        if conta is None:
            return pagina(request, "nao_encontrada.html", 404)
        recem = request.session.pop("senha_recem_criada", None)
        senha = recem["senha"] if recem and recem["conta"] == conta_id else None
        nova = bool(recem and recem.get("nova"))
        return pagina(request, "detalhe.html", conta=conta, senha_temporaria=senha, senha_nova=nova)

    return app


def _login_disponivel(con, nome: str) -> str:
    """nome.sobrenome sem acentos; se já existir, acrescenta um número (maria.silva2)."""
    partes = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower().split()
    base = re.sub(r"[^a-z.]", "", f"{partes[0]}.{partes[-1]}")
    login, n = base, 1
    while con.execute("SELECT 1 FROM contas WHERE login = ?", (login,)).fetchone():
        n += 1
        login = f"{base}{n}"
    return login
