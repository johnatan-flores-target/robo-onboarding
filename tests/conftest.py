import pytest
from fastapi.testclient import TestClient

USUARIO, SENHA = "rh.teste", "SenhaDeTeste123"


@pytest.fixture
def criar_cliente(tmp_path, monkeypatch):
    """Portal isolado por teste: banco próprio em pasta temporária."""
    def _criar(falha: str = "0") -> TestClient:
        monkeypatch.setenv("PORTAL_USUARIO", USUARIO)
        monkeypatch.setenv("PORTAL_SENHA", SENHA)
        monkeypatch.setenv("PORTAL_SEGREDO_SESSAO", "segredo-so-de-teste")
        monkeypatch.setenv("PORTAL_FALHA_PERCENTUAL", falha)
        monkeypatch.setenv("PORTAL_LENTIDAO_MS", "0")
        monkeypatch.setenv("PORTAL_BANCO", str(tmp_path / "portal.db"))
        from portal.app import criar_app
        return TestClient(criar_app())
    return _criar


@pytest.fixture
def cliente(criar_cliente):
    return criar_cliente()
