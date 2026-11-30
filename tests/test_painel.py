from fastapi.testclient import TestClient

from robo.estado import Estado
from robo.executor import Resultado
from robo.painel.app import criar_painel

SEGREDO = "segredo-de-teste"


def preparar(tmp_path):
    caminho = tmp_path / "estado.db"
    estado = Estado(caminho, SEGREDO)
    reg = estado.obter("52998224725", linha=2)
    reg.nome, reg.cpf_mascarado, reg.login, reg.status = "Ana Rocha", "***.982.247-**", "ana.rocha", "concluída"
    reg.contrato, reg.boas_vindas_em, reg.credenciais_em = "x.docx", "2026-12-01T12:00:00+00:00", "2026-12-01T12:00:05+00:00"
    estado.salvar(reg)
    relatorios = tmp_path / "relatorios"; relatorios.mkdir()
    (relatorios / "relatorio-1.xlsx").write_bytes(b"conteudo")
    execucao = estado.iniciar_execucao("admissoes.xlsx")
    estado.finalizar_execucao(execucao, [
        Resultado(2, "Ana Rocha", "***.982.247-**", "concluída", "", "conta criada", "ana.rocha"),
        Resultado(3, "Bruno Lima", "***.456.789-**", "rejeitada", "validação", "CPF inválido"),
    ], interrompida=False, relatorio=str(relatorios / "relatorio-1.xlsx"))
    estado.fechar()
    return TestClient(criar_painel(caminho, SEGREDO, relatorios)), execucao


def test_visao_geral_mostra_admissoes_e_historico(tmp_path):
    cliente, execucao = preparar(tmp_path)
    pagina = cliente.get("/").text
    assert "Ana Rocha" in pagina and "***.982.247-**" in pagina and "ana.rocha" in pagina
    assert f"/execucoes/{execucao}" in pagina
    assert "01/12 09:00" in pagina  # 12:00 UTC exibido no fuso de São Paulo


def test_detalhe_da_execucao_com_orientacao(tmp_path):
    cliente, execucao = preparar(tmp_path)
    pagina = cliente.get(f"/execucoes/{execucao}").text
    assert "Bruno Lima" in pagina and "Corrigir na planilha: CPF inválido." in pagina


def test_baixa_o_relatorio(tmp_path):
    cliente, execucao = preparar(tmp_path)
    r = cliente.get(f"/execucoes/{execucao}/relatorio")
    assert r.status_code == 200 and r.content == b"conteudo"


def test_nao_entrega_arquivo_fora_da_pasta_de_relatorios(tmp_path):
    """Mesmo que o banco aponte para outro arquivo, o painel não o entrega."""
    cliente, _ = preparar(tmp_path)
    segredo = tmp_path / "segredo.txt"; segredo.write_text("não pode vazar")
    estado = Estado(tmp_path / "estado.db", SEGREDO)
    outra = estado.iniciar_execucao("x.xlsx")
    estado.finalizar_execucao(outra, [], interrompida=False, relatorio=str(segredo))
    estado.fechar()
    assert cliente.get(f"/execucoes/{outra}/relatorio").status_code == 404


def test_sem_estado_mostra_orientacao(tmp_path):
    cliente = TestClient(criar_painel(tmp_path / "nao-existe.db", SEGREDO, tmp_path))
    assert "Ainda não há execuções" in cliente.get("/").text


def test_painel_nunca_mostra_senha(tmp_path):
    cliente, execucao = preparar(tmp_path)
    for url in ("/", f"/execucoes/{execucao}"):
        assert "senha" not in cliente.get(url).text.lower().replace("nenhuma senha é exibida", "")
