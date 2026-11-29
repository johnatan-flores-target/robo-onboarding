from datetime import date

import pytest
from openpyxl import Workbook

from dados.gerar_planilha import gerar, salvar
from robo.planilha import PlanilhaInvalida, ler_admissoes


def test_le_a_planilha_gerada(tmp_path):
    caminho = tmp_path / "admissoes.xlsx"
    salvar(gerar(12, hoje=date(2026, 12, 1)), caminho)
    admissoes = ler_admissoes(caminho)
    assert len(admissoes) == 12
    assert admissoes[0].linha == 2 and isinstance(admissoes[0].data_inicio, date)


def test_recusa_planilha_sem_colunas_obrigatorias(tmp_path):
    wb = Workbook(); wb.active.append(["nome", "cpf"]); wb.save(tmp_path / "x.xlsx")
    with pytest.raises(PlanilhaInvalida, match="email_pessoal"):
        ler_admissoes(tmp_path / "x.xlsx")


def test_planilha_inexistente_explica_como_gerar(tmp_path):
    with pytest.raises(PlanilhaInvalida, match="gerar_planilha"):
        ler_admissoes(tmp_path / "nao-existe.xlsx")
