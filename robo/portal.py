"""
Automação do Portal de Identidade pela interface (Playwright).
Os campos são localizados pelos rótulos e papéis que uma pessoa vê ("CPF", botão "Criar conta"),
o que deixa o robô resistente a mudanças internas do HTML.
"""
import re

from playwright.sync_api import Error as ErroDoNavegador
from playwright.sync_api import Page

from .modelos import Admissao, Conta


class PortalIndisponivel(Exception):
    """Falha passageira do portal (503): vale tentar de novo."""


class ErroNoPortal(Exception):
    """O portal recusou os dados: tentar de novo não resolve."""


class PortalInacessivel(Exception):
    """Não foi possível nem abrir o portal (fora do ar ou endereço errado)."""


class PortalIdentidade:
    def __init__(self, page: Page, url_base: str, tempo_limite_ms: int = 15_000):
        self.page = page
        self.url = url_base.rstrip("/")
        page.set_default_timeout(tempo_limite_ms)

    def entrar(self, usuario: str, senha: str) -> None:
        try:
            self.page.goto(f"{self.url}/login")
        except ErroDoNavegador as erro:
            raise PortalInacessivel(
                f"Não consegui abrir o portal em {self.url}. Ele está rodando? Suba com: bash scripts/subir-portal.sh"
            ) from erro
        self.page.get_by_label("Usuário").fill(usuario)
        self.page.get_by_label("Senha").fill(senha)
        self.page.get_by_role("button", name="Entrar").click()
        if self.page.get_by_role("alert").count():
            raise ErroNoPortal("Login recusado pelo portal: confira PORTAL_USUARIO e PORTAL_SENHA.")
        self.page.get_by_role("heading", name="Contas").wait_for()

    def buscar_por_cpf(self, cpf: str) -> Conta | None:
        """Consulta antes de criar: é o que garante que o robô nunca duplica uma conta."""
        digitos = re.sub(r"\D", "", cpf)
        self.page.goto(f"{self.url}/contas?cpf={digitos}")
        link = self.page.locator("tbody a").first
        if not link.count():
            return None
        link.click()
        return self._ler_conta(senha=None)

    def criar_conta(self, admissao: Admissao) -> Conta:
        self.page.goto(f"{self.url}/contas/nova")
        self.page.get_by_label("Nome completo").fill(admissao.nome)
        self.page.get_by_label("CPF").fill(admissao.cpf)
        self.page.get_by_label("Departamento").select_option(admissao.departamento)
        self.page.get_by_label("Cargo").fill(admissao.cargo)
        self.page.get_by_label("E-mail do gestor").fill(admissao.gestor_email)
        self.page.get_by_role("button", name="Criar conta").click()
        self.page.wait_for_load_state()

        titulo = self.page.get_by_role("heading", level=1).inner_text()
        if "indisponível" in titulo.lower():
            raise PortalIndisponivel("Portal temporariamente indisponível (503).")
        if titulo == "Conta já existe":
            # Outra execução (ou uma pessoa) criou a conta antes: segue com a existente, sem senha.
            self.page.locator("#conta-existente").click()
            return self._ler_conta(senha=None)
        if self.page.get_by_role("alert").count():
            raise ErroNoPortal(self.page.get_by_role("alert").inner_text())

        # A senha temporária aparece uma única vez: é capturada agora ou nunca.
        senha = self.page.locator("#senha-temporaria").inner_text()
        return self._ler_conta(senha=senha)

    def gerar_nova_senha(self, cpf: str) -> Conta:
        """Recupera credenciais nunca entregues: gera uma nova senha temporária pela interface."""
        if self.buscar_por_cpf(cpf) is None:
            raise ErroNoPortal("Conta não encontrada para gerar nova senha.")
        self.page.get_by_role("button", name="Gerar nova senha temporária").click()
        self.page.wait_for_load_state()
        if "indisponível" in self.page.get_by_role("heading", level=1).inner_text().lower():
            raise PortalIndisponivel("Portal temporariamente indisponível (503).")
        return self._ler_conta(senha=self.page.locator("#senha-temporaria").inner_text())

    def _ler_conta(self, senha: str | None) -> Conta:
        return Conta(
            login=self.page.locator("#login").inner_text().strip(),
            email=self.page.locator("#email").inner_text().strip(),
            senha_temporaria=senha,
        )

    def print_da_tela(self, caminho) -> None:
        self.page.screenshot(path=str(caminho), full_page=True)
