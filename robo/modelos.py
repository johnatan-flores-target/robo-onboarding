from dataclasses import dataclass, field
from datetime import date

from .validacao import mascarar_cpf, so_digitos


@dataclass(frozen=True)
class Admissao:
    """Uma linha da planilha do RH."""
    linha: int                  # número da linha na planilha (para o relatório apontar onde corrigir)
    nome: str
    cpf: str
    email_pessoal: str
    cargo: str
    departamento: str
    gestor_email: str
    data_inicio: date
    salario: float

    @property
    def cpf_digitos(self) -> str:
        return so_digitos(self.cpf)

    @property
    def cpf_mascarado(self) -> str:
        return mascarar_cpf(self.cpf)

    @property
    def primeiro_nome(self) -> str:
        return self.nome.split()[0]


@dataclass(frozen=True)
class Conta:
    """Conta no Portal de Identidade. A senha só existe quando a conta acabou de ser criada."""
    login: str
    email: str
    senha_temporaria: str | None = field(default=None, repr=False)  # repr=False: nunca aparece em logs

    @property
    def recem_criada(self) -> bool:
        return self.senha_temporaria is not None
