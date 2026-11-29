from datetime import date

from openpyxl import load_workbook

from dados.gerar_planilha import COLUNAS, gerar, salvar
from robo.validacao import validar_admissao

HOJE = date(2026, 12, 1)


def test_gera_sempre_as_mesmas_pessoas():
    assert gerar(semente=7, hoje=HOJE) == gerar(semente=7, hoje=HOJE)


def test_quatro_ultimas_linhas_tem_problemas_intencionais():
    linhas = gerar(12, hoje=HOJE)
    assert all(validar_admissao(l, hoje=HOJE) == [] for l in linhas[:8])
    assert validar_admissao(linhas[8], hoje=HOJE) == ["CPF inválido"]
    assert validar_admissao(linhas[9], hoje=HOJE) == ["data de início precisa ser futura"]
    assert validar_admissao(linhas[10], hoje=HOJE) == ["e-mail pessoal inválido"]
    assert linhas[11]["cpf"] == linhas[0]["cpf"]  # duplicada: válida isoladamente, o robô detecta


def test_salva_planilha_com_cabecalho(tmp_path):
    destino = tmp_path / "admissoes.xlsx"
    salvar(gerar(12, hoje=HOJE), destino)
    ws = load_workbook(destino).active
    assert [c.value for c in ws[1]] == COLUNAS
    assert ws.max_row == 13


def test_emails_ficticios_usam_dominio_reservado():
    """example.com nunca entrega mensagens: protege pessoas reais mesmo com configuração errada."""
    linhas = gerar(12, hoje=HOJE)
    validos = [l["email_pessoal"] for l in linhas if "@" in l["email_pessoal"]]
    assert validos and all(e.endswith("@example.com") for e in validos)
