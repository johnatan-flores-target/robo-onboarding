"""Formatação brasileira sem depender da configuração regional do sistema."""
from datetime import date

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]


def reais(valor: float) -> str:
    inteiro, centavos = f"{valor:,.2f}".split(".")
    return f"R$ {inteiro.replace(',', '.')},{centavos}"


def data_curta(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def data_extenso(d: date) -> str:
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def cpf_formatado(digitos: str) -> str:
    return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}"


def contar(quantidade: int, singular: str, plural: str) -> str:
    """contar(1, "concluída", "concluídas") -> "1 concluída"."""
    return f"{quantidade} {singular if quantidade == 1 else plural}"
