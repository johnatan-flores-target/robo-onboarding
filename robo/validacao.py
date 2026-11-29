"""Validações aplicadas a cada linha da planilha antes de o robô agir."""
import re
from datetime import date


def so_digitos(texto: str) -> str:
    return re.sub(r"\D", "", texto or "")


def cpf_valido(cpf: str) -> bool:
    """Confere os dois dígitos verificadores. Recusa sequências repetidas (111.111.111-11)."""
    d = so_digitos(cpf)
    if len(d) != 11 or d == d[0] * 11:
        return False
    for posicao in (9, 10):
        soma = sum(int(d[i]) * (posicao + 1 - i) for i in range(posicao))
        digito = (soma * 10) % 11 % 10
        if digito != int(d[posicao]):
            return False
    return True


def mascarar_cpf(cpf: str) -> str:
    """Para logs e relatórios: ***.456.789-** (LGPD: só o necessário para identificar)."""
    d = so_digitos(cpf)
    return f"***.{d[3:6]}.{d[6:9]}-**" if len(d) == 11 else "***"


def email_valido(email: str) -> bool:
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", (email or "").strip()))


def validar_admissao(linha: dict, hoje: date | None = None) -> list[str]:
    """Devolve a lista de problemas da linha (vazia se estiver tudo certo)."""
    hoje = hoje or date.today()
    problemas = []
    if len((linha.get("nome") or "").split()) < 2:
        problemas.append("nome incompleto")
    if not cpf_valido(linha.get("cpf", "")):
        problemas.append("CPF inválido")
    if not email_valido(linha.get("email_pessoal", "")):
        problemas.append("e-mail pessoal inválido")
    if not email_valido(linha.get("gestor_email", "")):
        problemas.append("e-mail do gestor inválido")
    inicio = linha.get("data_inicio")
    if not isinstance(inicio, date):
        problemas.append("data de início ausente")
    elif inicio <= hoje:
        problemas.append("data de início precisa ser futura")
    if not (linha.get("cargo") or "").strip():
        problemas.append("cargo ausente")
    return problemas
