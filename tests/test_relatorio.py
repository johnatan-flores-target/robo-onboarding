from datetime import datetime

from openpyxl import load_workbook

from robo.executor import Resultado
from robo.relatorio import gerar_relatorio, o_que_fazer

RESULTADOS = [
    Resultado(2, "Ana Rocha", "***.982.247-**", "concluída", "", "conta criada", "ana.rocha"),
    Resultado(3, "Bruno Lima", "***.444.777-**", "atenção", "credenciais", "conta já existia antes do robô", "bruno.lima"),
    Resultado(4, "Carla Dias", "***.456.789-**", "rejeitada", "validação", "CPF inválido"),
    Resultado(5, "Davi Reis", "***.111.222-**", "falhou", "conta", "PortalIndisponivel: Portal temporariamente indisponível (503)."),
]


def gerar(tmp_path):
    return load_workbook(gerar_relatorio(RESULTADOS, tmp_path, "admissoes.xlsx",
                                         datetime(2026, 12, 1, 9, 0, 0), datetime(2026, 12, 1, 9, 2, 5)))


def test_tres_abas_com_resumo_detalhe_e_acoes(tmp_path):
    wb = gerar(tmp_path)
    assert wb.sheetnames == ["Resumo", "Detalhe", "Ação necessária"]
    resumo = wb["Resumo"]
    assert resumo["B6"].value == "2 min 5 s"
    assert [resumo.cell(i, 2).value for i in range(10, 14)] == [1, 1, 1, 1]
    assert resumo["B14"].value == "=SUM(B10:B13)"
    assert wb["Detalhe"].max_row == 5


def test_acao_necessaria_so_tem_pendentes_com_orientacao(tmp_path):
    ws = gerar(tmp_path)["Ação necessária"]
    linhas = {ws.cell(i, 1).value: ws.cell(i, 8).value for i in range(2, ws.max_row + 1)}
    assert set(linhas) == {3, 4, 5}  # a concluída não aparece
    assert "Corrigir na planilha: CPF inválido." in linhas[4]
    assert "Confirmar com a TI" in linhas[3]
    assert 'retoma da etapa "conta"' in linhas[5] and "instável" in linhas[5]


def test_relatorio_nao_tem_cpf_completo_nem_senha(tmp_path):
    wb = gerar(tmp_path)
    textos = " ".join(str(c.value) for ws in wb for linha in ws.iter_rows() for c in linha if c.value)
    assert "***." in textos
    assert "529.982" not in textos and "Senha" not in textos


def test_execucao_sem_pendencias(tmp_path):
    caminho = gerar_relatorio(RESULTADOS[:1], tmp_path, "x.xlsx", datetime(2026, 12, 1), datetime(2026, 12, 1, 0, 0, 3))
    assert "Nada pendente" in load_workbook(caminho)["Ação necessária"]["B2"].value


def test_orientacao_para_falha_de_email():
    assert "servidor de e-mail" in o_que_fazer("falhou", "credenciais", "ConnectionError", 7)


def test_duracao_curta_sem_minutos(tmp_path):
    caminho = gerar_relatorio(RESULTADOS, tmp_path, "x.xlsx", datetime(2026, 12, 1, 9, 0, 0), datetime(2026, 12, 1, 9, 0, 9))
    assert load_workbook(caminho)["Resumo"]["B6"].value == "9 s"


def test_abas_de_tabela_saem_prontas_para_imprimir(tmp_path):
    ws = gerar(tmp_path)["Ação necessária"]
    assert ws.page_setup.orientation == "landscape" and ws.page_setup.fitToWidth == 1
    assert ws.print_title_rows.endswith("$1:$1")  # cabeçalho repetido em cada página
