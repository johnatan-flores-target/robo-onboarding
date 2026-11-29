"""Geração do contrato de trabalho em Word (python-docx), a partir de um modelo montado em código."""
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

from .formatos import cpf_formatado, data_curta, data_extenso, reais
from .modelos import Admissao, Conta

EMPRESA = "Nimbus Tecnologia Ltda."   # fictícia
AZUL = RGBColor(0x1F, 0x4E, 0x79)


def gerar_contrato(admissao: Admissao, conta: Conta, pasta: Path, emitido_em: date | None = None) -> Path:
    emitido_em = emitido_em or date.today()
    doc = Document()
    estilo = doc.styles["Normal"]
    estilo.font.name = "Calibri"
    estilo.font.size = Pt(11)

    titulo = doc.add_heading("Contrato Individual de Trabalho", level=1)
    titulo.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in titulo.runs:
        run.font.color.rgb = AZUL
    aviso = doc.add_paragraph("Documento de demonstração gerado automaticamente. Empresa e pessoa fictícias.")
    aviso.alignment = WD_ALIGN_PARAGRAPH.CENTER
    aviso.runs[0].italic = True
    aviso.runs[0].font.size = Pt(9)

    doc.add_heading("Partes", level=2)
    doc.add_paragraph(f"EMPREGADORA: {EMPRESA}")  # o nome já termina em ponto
    doc.add_paragraph(f"EMPREGADO(A): {admissao.nome}, inscrito(a) no CPF sob o nº {cpf_formatado(admissao.cpf_digitos)}.")

    doc.add_heading("Condições", level=2)
    tabela = doc.add_table(rows=0, cols=2)
    tabela.style = "Table Grid"  # grade simples: todas as linhas são dados, sem linha de cabeçalho
    for rotulo, valor in [
        ("Cargo", admissao.cargo),
        ("Departamento", admissao.departamento),
        ("Gestor imediato", admissao.gestor_email),
        ("Data de início", data_curta(admissao.data_inicio)),
        ("Salário mensal", reais(admissao.salario)),
        ("Login corporativo", conta.login),
        ("E-mail corporativo", conta.email),
    ]:
        celulas = tabela.add_row().cells
        celulas[0].text, celulas[1].text = rotulo, valor
        celulas[0].paragraphs[0].runs[0].bold = True

    doc.add_heading("Cláusulas", level=2)
    for clausula in [
        f"O(A) EMPREGADO(A) exercerá a função de {admissao.cargo}, no departamento de {admissao.departamento}.",
        f"O contrato tem início em {data_extenso(admissao.data_inicio)}, com período de experiência de 90 dias.",
        f"A remuneração mensal será de {reais(admissao.salario)}, paga até o 5º dia útil do mês seguinte.",
        "O(A) EMPREGADO(A) compromete-se a seguir as políticas de segurança da informação e de proteção de dados.",
    ]:
        doc.add_paragraph(clausula, style="List Number")

    doc.add_paragraph()
    doc.add_paragraph(f"São Paulo, {data_extenso(emitido_em)}.")
    for parte in (EMPRESA, admissao.nome):
        doc.add_paragraph("\n______________________________________")
        doc.add_paragraph(parte)

    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"contrato-{conta.login}.docx"
    doc.save(destino)
    return destino
