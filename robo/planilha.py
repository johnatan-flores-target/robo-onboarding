"""Leitura da planilha de admissões."""
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

from .modelos import Admissao

COLUNAS_OBRIGATORIAS = ["nome", "cpf", "email_pessoal", "cargo", "departamento", "gestor_email", "data_inicio", "salario"]


class PlanilhaInvalida(Exception):
    pass


def ler_admissoes(caminho: Path) -> list[Admissao]:
    if not caminho.exists():
        raise PlanilhaInvalida(f"Planilha não encontrada: {caminho}. Gere com: python -m dados.gerar_planilha")
    ws = load_workbook(caminho, read_only=True, data_only=True).active
    linhas = ws.iter_rows(values_only=True)
    cabecalho = [str(c).strip().lower() if c else "" for c in next(linhas, [])]
    faltando = [c for c in COLUNAS_OBRIGATORIAS if c not in cabecalho]
    if faltando:
        raise PlanilhaInvalida(f"Colunas ausentes na planilha: {', '.join(faltando)}")
    indice = {nome: cabecalho.index(nome) for nome in COLUNAS_OBRIGATORIAS}

    admissoes = []
    for numero, valores in enumerate(linhas, start=2):
        if not valores or all(v in (None, "") for v in valores):
            continue  # linha em branco no meio da planilha
        v = {nome: valores[i] for nome, i in indice.items()}
        admissoes.append(Admissao(
            linha=numero,
            nome=str(v["nome"] or "").strip(),
            cpf=str(v["cpf"] or "").strip(),
            email_pessoal=str(v["email_pessoal"] or "").strip(),
            cargo=str(v["cargo"] or "").strip(),
            departamento=str(v["departamento"] or "").strip(),
            gestor_email=str(v["gestor_email"] or "").strip().lower(),
            data_inicio=_como_data(v["data_inicio"]),
            salario=float(v["salario"] or 0),
        ))
    return admissoes


def _como_data(valor) -> date | None:
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, str):
        for formato in ("%d/%m/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(valor.strip(), formato).date()
            except ValueError:
                pass
    return None
