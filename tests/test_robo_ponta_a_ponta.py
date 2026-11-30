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
from robo.executor import ATENCAO, CONCLUIDA, FALHOU, REJEITADA, executar
from robo.planilha import ler_admissoes

HOJE = date(2026, 12, 1)


def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def subir_portal(tmp_path, monkeypatch):
    servidores = []

    def _subir(falha: str = "0", semente: str = "") -> str:
        monkeypatch.setenv("PORTAL_USUARIO", "rh.robo")
        monkeypatch.setenv("PORTAL_SENHA", "SenhaDeTeste123")
        monkeypatch.setenv("PORTAL_SEGREDO_SESSAO", "segredo-de-teste")
        monkeypatch.setenv("PORTAL_FALHA_PERCENTUAL", falha)
        monkeypatch.setenv("PORTAL_FALHA_SEMENTE", semente)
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


def config(url: str, saida: Path, tentativas: int = 3) -> Config:
    # espera_inicial=0: as novas tentativas acontecem sem pausa, para os testes serem rápidos.
    return Config(portal_url=url, portal_usuario="rh.robo", portal_senha="SenhaDeTeste123",
                  smtp_host="-", smtp_porta=0, remetente="rh@nimbus.local", pasta_saida=saida,
                  segredo_estado="segredo-de-teste", tentativas=tentativas, espera_inicial=0)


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
    assert all(m["Date"] and m["Message-ID"] for m in enviados)


def test_rodar_de_novo_nao_repete_nada(subir_portal, planilha, tmp_path):
    url = subir_portal()
    executar(planilha, config(url, tmp_path / "saida"), enviar=lambda m: None, hoje=HOJE)

    enviados = []
    resultados = executar(planilha, config(url, tmp_path / "saida"), enviar=enviados.append, hoje=HOJE)
    concluidas = [r for r in resultados if r.status == CONCLUIDA]
    assert len(concluidas) == 8 and all(r.detalhe == "já concluída em execução anterior" for r in concluidas)
    assert enviados == []  # nenhum e-mail repetido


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


def recebidos(enviados, assunto_inicio):
    return Counter(m["To"] for m in enviados if m["Subject"].startswith(assunto_inicio))


def test_portal_instavel_com_novas_tentativas_conclui_tudo(subir_portal, planilha, tmp_path):
    # 40% de falha, com semente fixa: a sequência de falhas é sempre a mesma (teste reproduzível).
    url = subir_portal(falha="0.4", semente="7")
    resultados = executar(planilha, config(url, tmp_path / "saida", tentativas=8), enviar=lambda m: None, hoje=HOJE)
    assert Counter(r.status for r in resultados) == {CONCLUIDA: 8, REJEITADA: 4}


def test_credenciais_que_falharam_sao_recuperadas_sem_repetir_boas_vindas(subir_portal, planilha, tmp_path):
    url = subir_portal()

    # 1ª execução: o envio das credenciais falha sempre (servidor cai bem nessa hora).
    def falha_nas_credenciais(m):
        if m["Subject"] == "Seu acesso à Nimbus":
            raise ConnectionError("servidor de e-mail caiu")
        primeira.append(m)
    primeira = []
    r1 = executar(planilha, config(url, tmp_path / "saida", tentativas=2), enviar=falha_nas_credenciais, hoje=HOJE)
    assert [r.etapa for r in r1 if r.status == FALHOU] == ["credenciais"] * 8
    assert len(recebidos(primeira, "Bem-vindo")) == 8

    # 2ª execução: a senha da 1ª se perdeu; o robô gera outra pelo portal e entrega.
    segunda = []
    r2 = executar(planilha, config(url, tmp_path / "saida"), enviar=segunda.append, hoje=HOJE)
    concluidas = [r for r in r2 if r.status == CONCLUIDA]
    assert len(concluidas) == 8 and all("nova senha gerada" in r.detalhe for r in concluidas)
    assert recebidos(segunda, "Bem-vindo") == Counter()            # boas-vindas não se repetem
    assert set(recebidos(segunda, "Seu acesso").values()) == {1}   # uma credencial por pessoa
    assert len(recebidos(segunda, "Seu acesso")) == 8


def test_conta_criada_antes_do_robo_fica_em_atencao_e_senha_nao_muda(subir_portal, planilha, tmp_path):
    import os
    import sqlite3
    url = subir_portal()
    # Contas criadas "por fora" (simulado com outra execução, cujo estado o robô não conhece).
    executar(planilha, config(url, tmp_path / "outra-pasta"), enviar=lambda m: None, hoje=HOJE)
    hashes_antes = sqlite3.connect(os.environ["PORTAL_BANCO"]).execute("SELECT senha_hash FROM contas ORDER BY id").fetchall()

    enviados = []
    resultados = executar(planilha, config(url, tmp_path / "saida"), enviar=enviados.append, hoje=HOJE)
    atencao = [r for r in resultados if r.status == ATENCAO]
    assert len(atencao) == 8 and all("senha não alterada" in r.detalhe for r in atencao)
    assert recebidos(enviados, "Seu acesso") == Counter()   # nenhuma credencial enviada
    hashes_depois = sqlite3.connect(os.environ["PORTAL_BANCO"]).execute("SELECT senha_hash FROM contas ORDER BY id").fetchall()
    assert hashes_depois == hashes_antes                    # nenhuma senha alterada


def test_interrompido_com_ctrl_c_retoma_sem_duplicar(subir_portal, planilha, tmp_path):
    url = subir_portal()
    enviados = []

    def interrompe_no_quinto_email(m):
        if len(enviados) == 4:
            raise KeyboardInterrupt
        enviados.append(m)

    with pytest.raises(KeyboardInterrupt):
        executar(planilha, config(url, tmp_path / "saida"), enviar=interrompe_no_quinto_email, hoje=HOJE)
    assert len(enviados) == 4

    resultados = executar(planilha, config(url, tmp_path / "saida"), enviar=enviados.append, hoje=HOJE)
    assert Counter(r.status for r in resultados) == {CONCLUIDA: 8, REJEITADA: 4}
    # Somando as duas execuções: exatamente um e-mail de cada tipo por pessoa.
    assert set(recebidos(enviados, "Bem-vindo").values()) == {1} and len(recebidos(enviados, "Bem-vindo")) == 8
    assert set(recebidos(enviados, "Seu acesso").values()) == {1} and len(recebidos(enviados, "Seu acesso")) == 8


def test_cada_execucao_gera_relatorio_e_entra_no_historico(subir_portal, planilha, tmp_path):
    from openpyxl import load_workbook
    from robo.estado import Estado
    url = subir_portal()
    primeira = executar(planilha, config(url, tmp_path / "saida"), enviar=lambda m: None, hoje=HOJE)
    segunda = executar(planilha, config(url, tmp_path / "saida"), enviar=lambda m: None, hoje=HOJE)

    assert primeira.relatorio.exists() and segunda.relatorio.exists()
    acoes = load_workbook(primeira.relatorio)["Ação necessária"]
    assert acoes.max_row == 5  # cabeçalho + as 4 rejeitadas

    estado = Estado(tmp_path / "saida" / "estado.db", "segredo-de-teste")
    historico = estado.execucoes()
    assert [h["id"] for h in historico] == [segunda.id, primeira.id]
    assert (historico[1]["concluidas"], historico[1]["rejeitadas"], historico[1]["interrompida"]) == (8, 4, 0)
    assert len(estado.resultados_da_execucao(primeira.id)) == 12
    assert {a["nome"] for a in estado.admissoes()} >= {planilha[0].nome}


def test_execucao_interrompida_fica_marcada_no_historico(subir_portal, planilha, tmp_path):
    from robo.estado import Estado
    url = subir_portal()

    def interrompe(m):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        executar(planilha, config(url, tmp_path / "saida"), enviar=interrompe, hoje=HOJE)
    execucao = Estado(tmp_path / "saida" / "estado.db", "segredo-de-teste").execucoes()[0]
    assert execucao["interrompida"] == 1 and execucao["relatorio"]


def test_relatorio_usa_horario_de_brasilia(subir_portal, planilha, tmp_path):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from openpyxl import load_workbook
    execucao = executar(planilha, config(subir_portal(), tmp_path / "saida"), enviar=lambda m: None, hoje=HOJE)
    inicio = load_workbook(execucao.relatorio)["Resumo"]["B4"].value
    agora_sp = datetime.now(ZoneInfo("America/Sao_Paulo"))
    assert inicio.startswith(agora_sp.strftime("%d/%m/%Y %H"))


def test_grava_video_da_sessao_para_auditoria(subir_portal, planilha, tmp_path):
    pasta = tmp_path / "videos"
    executar(planilha[:2], config(subir_portal(), tmp_path / "saida"), enviar=lambda m: None, hoje=HOJE, gravar_video=pasta)
    videos = list(pasta.glob("*.webm"))
    assert len(videos) == 1 and videos[0].stat().st_size > 10_000
