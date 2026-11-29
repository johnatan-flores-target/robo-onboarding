"""
Gera a planilha de admissões com pessoas fictícias (Faker pt_BR, semente fixa).
Algumas linhas têm problemas de propósito, para o robô demonstrar que as identifica:
CPF inválido, data de início no passado, e-mail malformado e CPF repetido.

Uso: python -m dados.gerar_planilha [--quantidade 12] [--saida dados/admissoes.xlsx]
"""
import argparse
import random
import unicodedata
from datetime import date, timedelta
from pathlib import Path

from faker import Faker
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

COLUNAS = ["nome", "cpf", "email_pessoal", "cargo", "departamento", "gestor_email", "data_inicio", "salario"]
CARGOS = {
    "Comercial": ["Executivo de Vendas", "Analista Comercial"],
    "Financeiro": ["Analista Financeiro", "Assistente Contábil"],
    "Marketing": ["Analista de Marketing", "Designer"],
    "Operações": ["Analista de Operações", "Coordenador de Logística"],
    "Recursos Humanos": ["Analista de RH", "Recrutador"],
    "Tecnologia": ["Desenvolvedor", "Analista de Suporte", "Engenheiro de Dados"],
}
GESTORES = {d: f"gestor.{d.split()[0].lower().replace('ç', 'c').replace('õ', 'o')}@nimbus.local" for d in CARGOS}


def email_ficticio(nome: str) -> str:
    """
    nome.sobrenome@example.com. O domínio example.com é reservado (RFC 2606) e nunca entrega
    mensagens: mesmo que o robô seja apontado para um servidor de e-mail real por engano,
    nada chega a uma pessoa de verdade.
    """
    ascii_ = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower().split()
    return f"{ascii_[0]}.{ascii_[-1]}@example.com"


def gerar(quantidade: int = 12, semente: int = 42, hoje: date | None = None) -> list[dict]:
    hoje = hoje or date.today()
    fake = Faker("pt_BR")
    Faker.seed(semente)
    rnd = random.Random(semente)
    linhas = []
    for _ in range(quantidade):
        depto = rnd.choice(list(CARGOS))
        nome = f"{fake.first_name()} {fake.last_name()}"
        linhas.append({
            "nome": nome,
            "cpf": fake.cpf(),
            "email_pessoal": email_ficticio(nome),
            "cargo": rnd.choice(CARGOS[depto]),
            "departamento": depto,
            "gestor_email": GESTORES[depto],
            "data_inicio": hoje + timedelta(days=rnd.randint(5, 30)),
            "salario": round(rnd.uniform(3500, 14000), -1),
        })
    # Problemas intencionais (as 4 últimas linhas), para o robô reportar sem travar o restante.
    if quantidade >= 8:
        linhas[-4]["cpf"] = "123.456.789-00"                       # dígitos verificadores errados
        linhas[-3]["data_inicio"] = hoje - timedelta(days=3)        # data no passado
        linhas[-2]["email_pessoal"] = "sem-arroba.example.com"      # e-mail malformado
        linhas[-1]["cpf"] = linhas[0]["cpf"]                        # mesma pessoa duas vezes
    return linhas


def salvar(linhas: list[dict], saida: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Admissões"
    ws.append(COLUNAS)
    for linha in linhas:
        ws.append([linha[c] for c in COLUNAS])
    for celula in ws[1]:
        celula.font = Font(bold=True, color="FFFFFF")
        celula.fill = PatternFill("solid", fgColor="1F4E79")
        celula.alignment = Alignment(horizontal="center")
    for linha in ws.iter_rows(min_row=2):
        linha[6].number_format = "DD/MM/YYYY"
        linha[7].number_format = '"R$" #,##0.00'
    for i, largura in enumerate([28, 16, 30, 26, 18, 30, 13, 13], start=1):
        ws.column_dimensions[get_column_letter(i)].width = largura
    ws.freeze_panes = "A2"
    saida.parent.mkdir(parents=True, exist_ok=True)
    wb.save(saida)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--quantidade", type=int, default=12)
    parser.add_argument("--saida", type=Path, default=Path("dados/admissoes.xlsx"))
    args = parser.parse_args()
    salvar(gerar(args.quantidade), args.saida)
    print(f"Planilha gerada: {args.saida} ({args.quantidade} admissões, 4 com problemas intencionais)")


if __name__ == "__main__":
    main()
