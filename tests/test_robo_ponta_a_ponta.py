"""
Ponta a ponta: sobe o portal de verdade, roda o robô com um navegador real (Playwright)
e confere contas, contratos e e-mails. Os e-mails são capturados em memória.
"""
import socket
import threading
import time
from collections import Counter
from datetime import date
from pathlib import Path

import pytest
import uvicorn

from dados.gerar_planilha import gerar, salvar
from robo.config import Config
from robo.executor import CONCLUIDA, FALHOU, REJEITADA, executar
from robo.planilha import ler_admissoes

HOJE = date(2026, 12, 1)


def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def subir_portal(tmp_path, monkeypatch):
    servidores = []

    def _subir(falha: str = "0") -> str:
        monkeypatch.setenv("PORTAL_USUARIO", "rh.robo")
        monkeypatch.setenv("PORTAL_SENHA", "SenhaDeTeste123")
        monkeypatch.setenv("PORTAL_SEGREDO_SESSAO", "segredo-de-teste")
        monkeypatch.setenv("PORTAL_FALHA_PERCENTUAL", falha)
        monkeypatch.setenv("PORTAL_LENTIDAO_MS", "0")
        monkeypatch.setenv("PORTAL_BANCO", str(tmp_path / "portal.db"))
        from portal.app import criar_app
        porta = porta_livre()
        servidor = uvicorn.Server(uvicorn.Config(criar_app(), host="127.0.0.1", port=porta, log_level="warning"))
        threading.Thread(target=servidor.run, daemon=True).start()
        while not servidor.started:
            time.sleep(0.05)
        servidores.append(servidor)
        return f"http://127.0.0.1:{porta}"

    yield _subir
    for s in servidores:
        s.should_exit = True


def config(url: str, saida: Path) -> Config:
    return Config(portal_url=url, portal_usuario="rh.robo", portal_senha="SenhaDeTeste123",
                  smtp_host="-", smtp_porta=0, remetente="rh@nimbus.local", pasta_saida=saida)


@pytest.fixture
def planilha(tmp_path):
    caminho = tmp_path / "admissoes.xlsx"
    salvar(gerar(12, hoje=HOJE), caminho)
    return ler_admissoes(caminho)


def test_onboarding_completo(subir_portal, planilha, tmp_path):
    enviados = []
    resultados = executar(planilha, config(subir_portal(), tmp_path / "saida"), enviar=enviados.append, hoje=HOJE)

    assert Counter(r.status for r in resultados) == {CONCLUIDA: 8, REJEITADA: 4}
    rejeitadas = {r.linha: r.detalhe for r in resultados if r.status == REJEITADA}
    assert "CPF inválido" in rejeitadas[10]
    assert "CPF repetido na planilha (já está na linha 2)" in rejeitadas[13]

    # 8 contratos, e dois e-mails por pessoa: boas-vindas + credenciais
    assert len(list((tmp_path / "saida" / "contratos").glob("*.docx"))) == 8
    assert Counter(m["Subject"].startswith("Bem-vindo") for m in enviados) == {True: 8, False: 8}


def test_rodar_de_novo_nao_duplica_contas(subir_portal, planilha, tmp_path):
    url = subir_portal()
    executar(planilha, config(url, tmp_path / "s1"), enviar=lambda m: None, hoje=HOJE)

    enviados = []
    resultados = executar(planilha, config(url, tmp_path / "s2"), enviar=enviados.append, hoje=HOJE)
    concluidas = [r for r in resultados if r.status == CONCLUIDA]
    assert len(concluidas) == 8
    assert all("já existia" in r.detalhe for r in concluidas)
    # sem senha nova, só sai o e-mail de boas-vindas
    assert len(enviados) == 8 and all(m["Subject"].startswith("Bem-vindo") for m in enviados)


def test_portal_fora_do_ar_registra_falha_com_print_e_segue(subir_portal, planilha, tmp_path):
    resultados = executar(planilha, config(subir_portal(falha="1"), tmp_path / "saida"), enviar=lambda m: None, hoje=HOJE)
    falhas = [r for r in resultados if r.status == FALHOU]
    assert len(falhas) == 8 and all(r.etapa == "conta" for r in falhas)
    assert all("PortalIndisponivel" in r.detalhe for r in falhas)
    assert len(list((tmp_path / "saida" / "erros").glob("*.png"))) == 8


def test_portal_fora_do_ar_antes_de_comecar_da_mensagem_clara(tmp_path, planilha):
    from robo.portal import PortalInacessivel
    with pytest.raises(PortalInacessivel, match="subir-portal.sh"):
        executar(planilha, config(f"http://127.0.0.1:{porta_livre()}", tmp_path), enviar=lambda m: None, hoje=HOJE)


def test_email_fora_do_ar_impede_o_inicio_sem_criar_contas(subir_portal, planilha, tmp_path):
    from robo.emails import EnviadorSmtp, ServicoDeEmailInacessivel
    url = subir_portal()
    with pytest.raises(ServicoDeEmailInacessivel, match="Nenhuma conta foi criada"):
        executar(planilha, config(url, tmp_path), enviar=EnviadorSmtp("127.0.0.1", porta_livre()), hoje=HOJE)
    # Confere no banco do portal que nada foi criado. O robô para tão cedo que, numa instalação
    # nova, a tabela de contas nem chega a existir.
    import os
    import sqlite3
    con = sqlite3.connect(os.environ["PORTAL_BANCO"])
    tem_tabela = con.execute("SELECT 1 FROM sqlite_master WHERE name = 'contas'").fetchone()
    assert not tem_tabela or con.execute("SELECT count(*) FROM contas").fetchone()[0] == 0
