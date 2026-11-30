"""
Relatório da execução em Excel, para o RH: resumo, detalhe por linha e o que precisa de ação.
Nunca contém senha nem CPF completo (só mascarado).
"""
from collections import Counter
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import PieChart, Reference
from openpyxl.chart.series import DataPoint
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

AZUL = "1F4E79"
CORES = {  # fundo e texto por status
    "concluída": ("E6F4EA", "1E6B3A"),
    "atenção": ("FFF4CE", "7A5B00"),
    "rejeitada": ("FDE7E9", "A4262C"),
    "falhou": ("FDE7E9", "A4262C"),
}
ORDEM = ["concluída", "atenção", "rejeitada", "falhou"]
BORDA = Border(bottom=Side(style="thin", color="C9D3DD"))


def o_que_fazer(status: str, etapa: str, detalhe: str, linha: int) -> str:
    """Orientação prática para cada tipo de problema."""
    if status == "rejeitada":
        return f"Corrigir na planilha: {detalhe}. Depois, rodar o robô de novo."
    if status == "atenção":
        return ("A conta já existia antes do robô. Confirmar com a TI se a pessoa já tem acesso; "
                "as credenciais não foram enviadas.")
    if status == "falhou":
        dica = f"Rodar o robô de novo: ele retoma da etapa \"{etapa}\"."
        if "Indisponivel" in detalhe or "Timeout" in detalhe:
            return dica + " O portal estava instável; se persistir, avisar a TI."
        if "e-mail" in etapa or "credenciais" in etapa:
            return dica + " Verificar se o servidor de e-mail está no ar."
        return dica + f" Se persistir, ver o print em saida/erros/linha{linha}-*.png."
    return ""


def gerar_relatorio(resultados, pasta: Path, planilha: str, iniciada: datetime, terminada: datetime,
                    interrompida: bool = False) -> Path:
    wb = Workbook()
    _aba_resumo(wb.active, resultados, planilha, iniciada, terminada, interrompida)
    _aba_tabela(wb.create_sheet("Detalhe"), resultados, acao=False)
    pendentes = [r for r in resultados if r.status != "concluída"]
    _aba_tabela(wb.create_sheet("Ação necessária"), pendentes, acao=True)

    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"relatorio-{terminada:%Y%m%d-%H%M%S}.xlsx"
    wb.save(destino)
    return destino


def _aba_resumo(ws, resultados, planilha, iniciada, terminada, interrompida):
    ws.title = "Resumo"
    ws["A1"] = "Robô de Onboarding: relatório da execução"
    ws["A1"].font = Font(bold=True, size=14, color=AZUL)
    duracao = int((terminada - iniciada).total_seconds())
    info = [
        ("Planilha", planilha),
        ("Início", iniciada.strftime("%d/%m/%Y %H:%M:%S")),
        ("Fim", terminada.strftime("%d/%m/%Y %H:%M:%S")),
        ("Duração", f"{duracao // 60} min {duracao % 60} s" if duracao >= 60 else f"{duracao} s"),
        ("Situação", "INTERROMPIDA: rode de novo para continuar" if interrompida else "Completa"),
    ]
    for i, (rotulo, valor) in enumerate(info, start=3):
        ws.cell(i, 1, rotulo).font = Font(bold=True)
        ws.cell(i, 2, valor)

    total = Counter(r.status for r in resultados)
    ws["A9"], ws["B9"] = "Status", "Quantidade"
    for c in (ws["A9"], ws["B9"]):
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor=AZUL)
    for i, status in enumerate(ORDEM, start=10):
        celula = ws.cell(i, 1, status.capitalize())
        fundo, texto = CORES[status]
        celula.fill, celula.font = PatternFill("solid", fgColor=fundo), Font(bold=True, color=texto)
        ws.cell(i, 2, total[status])
    ws.cell(14, 1, "Total").font = Font(bold=True)
    ws.cell(14, 2, "=SUM(B10:B13)").font = Font(bold=True)  # fórmula: continua certa se alguém editar

    grafico = PieChart()
    grafico.title = "Resultado por status"
    grafico.add_data(Reference(ws, min_col=2, min_row=9, max_row=13), titles_from_data=True)
    grafico.set_categories(Reference(ws, min_col=1, min_row=10, max_row=13))
    grafico.height, grafico.width = 7, 11
    # Cada fatia com a mesma cor do status na tabela (verde, amarelo, vermelho claro, vermelho).
    cores_fatias = ["2E7D4F", "D4A017", "E57373", "A4262C"]
    for i, cor in enumerate(cores_fatias):
        ponto = DataPoint(idx=i)
        ponto.graphicalProperties.solidFill = cor
        grafico.series[0].data_points.append(ponto)
    ws.add_chart(grafico, "A16")  # abaixo da tabela: cabe numa folha A4 se alguém imprimir
    ws.column_dimensions["A"].width = 14
    ws.column_dimensions["B"].width = 44


def _aba_tabela(ws, resultados, acao: bool):
    colunas = ["Linha", "Nome", "CPF", "Status", "Etapa", "Login", "Detalhe"] + (["O que fazer"] if acao else [])
    larguras = [7, 28, 16, 12, 22, 20, 60] + ([70] if acao else [])
    ws.append(colunas)
    for celula in ws[1]:
        celula.font = Font(bold=True, color="FFFFFF")
        celula.fill = PatternFill("solid", fgColor=AZUL)
        celula.alignment = Alignment(vertical="center")
    if not resultados:
        ws.append(["", "Nada pendente: todas as admissões foram concluídas."])
    for r in resultados:
        linha = [r.linha, r.nome, r.cpf, r.status, r.etapa, r.login, r.detalhe]
        if acao:
            linha.append(o_que_fazer(r.status, r.etapa, r.detalhe, r.linha))
        ws.append(linha)
        fundo, texto = CORES.get(r.status, ("FFFFFF", "000000"))
        status_cel = ws.cell(ws.max_row, 4)
        status_cel.fill, status_cel.font = PatternFill("solid", fgColor=fundo), Font(bold=True, color=texto)
        for celula in ws[ws.max_row]:
            celula.border = BORDA
            celula.alignment = Alignment(vertical="top", wrap_text=True)
    for i, largura in enumerate(larguras, start=1):
        ws.column_dimensions[get_column_letter(i)].width = largura
    ws.freeze_panes = "A2"
    if resultados:
        ws.auto_filter.ref = ws.dimensions  # filtros no cabeçalho
    # Impressão: paisagem, ajustada à largura da folha, com o cabeçalho repetido em cada página.
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "1:1"
