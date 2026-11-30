import re

from tests.conftest import SENHA, USUARIO


def csrf(cliente, caminho):
    return re.search(r'name="csrf" value="([^"]+)"', cliente.get(caminho).text).group(1)


def entrar(cliente):
    r = cliente.post("/login", data={"usuario": USUARIO, "senha": SENHA, "csrf": csrf(cliente, "/login")}, follow_redirects=False)
    assert r.status_code == 303


def nova_conta(cliente, **campos):
    dados = {"nome": "Maria Silva", "cpf": "529.982.247-25", "departamento": "Tecnologia",
             "cargo": "Desenvolvedora", "gestor_email": "gestor.tecnologia@nimbus.local", **campos}
    return cliente.post("/contas", data={**dados, "csrf": csrf(cliente, "/contas/nova")}, follow_redirects=False)


def test_exige_login(cliente):
    r = cliente.get("/contas", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_recusa_senha_errada(cliente):
    r = cliente.post("/login", data={"usuario": USUARIO, "senha": "errada", "csrf": csrf(cliente, "/login")})
    assert r.status_code == 401 and "inválidos" in r.text


def test_recusa_formulario_sem_csrf(cliente):
    r = cliente.post("/login", data={"usuario": USUARIO, "senha": SENHA, "csrf": "forjado"})
    assert r.status_code == 400


def test_cria_conta_e_mostra_senha_uma_unica_vez(cliente):
    entrar(cliente)
    r = nova_conta(cliente)
    assert r.status_code == 303
    detalhe = cliente.get(r.headers["location"])
    assert 'id="login">maria.silva<' in detalhe.text
    assert re.search(r'id="senha-temporaria">[A-Za-z0-9]{12}<', detalhe.text)
    # recarregar a página não mostra a senha de novo
    assert "senha-temporaria" not in cliente.get(r.headers["location"]).text


def test_cpf_repetido_nao_cria_segunda_conta(cliente):
    entrar(cliente)
    nova_conta(cliente)
    r = nova_conta(cliente, nome="Maria Silva Souza", cpf="52998224725")
    assert r.status_code == 409 and "conta-existente" in r.text


def test_login_repetido_ganha_numero(cliente):
    entrar(cliente)
    nova_conta(cliente)
    r = nova_conta(cliente, cpf="111.444.777-35")
    assert 'id="login">maria.silva2<' in cliente.get(r.headers["location"]).text


def test_busca_por_cpf(cliente):
    entrar(cliente)
    nova_conta(cliente)
    assert "Maria Silva" in cliente.get("/contas", params={"cpf": "529.982.247-25"}).text
    assert "Nenhuma conta encontrada" in cliente.get("/contas", params={"cpf": "111.444.777-35"}).text


def test_dados_invalidos_retornam_422(cliente):
    entrar(cliente)
    r = nova_conta(cliente, departamento="Inexistente", gestor_email="sem-arroba")
    assert r.status_code == 422 and "Departamento inválido" in r.text


def test_instabilidade_simulada_retorna_503(criar_cliente):
    cliente = criar_cliente(falha="1")
    entrar(cliente)
    r = nova_conta(cliente)
    assert r.status_code == 503 and "temporariamente indisponível" in r.text


def test_gera_nova_senha_temporaria_e_invalida_a_anterior(cliente):
    import sqlite3
    import os
    entrar(cliente)
    url = nova_conta(cliente).headers["location"]
    cliente.get(url)  # consome a exibição da senha original
    hash_antigo = sqlite3.connect(os.environ["PORTAL_BANCO"]).execute("SELECT senha_hash FROM contas").fetchone()[0]

    token = csrf(cliente, url)
    r = cliente.post(f"{url}/nova-senha", data={"csrf": token}, follow_redirects=False)
    pagina = cliente.get(r.headers["location"]).text
    assert "Nova senha temporária gerada" in pagina
    assert re.search(r'id="senha-temporaria">[A-Za-z0-9]{12}<', pagina)
    hash_novo = sqlite3.connect(os.environ["PORTAL_BANCO"]).execute("SELECT senha_hash FROM contas").fetchone()[0]
    assert hash_novo != hash_antigo


def test_nova_senha_exige_csrf(cliente):
    entrar(cliente)
    url = nova_conta(cliente).headers["location"]
    cliente.get(url)
    r = cliente.post(f"{url}/nova-senha", data={"csrf": "forjado"})
    assert "senha-temporaria" not in r.text
