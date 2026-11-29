from datetime import date

import pytest

from robo.validacao import cpf_valido, mascarar_cpf, validar_admissao


@pytest.mark.parametrize("cpf", ["529.982.247-25", "52998224725", "111.444.777-35"])
def test_cpf_valido(cpf):
    assert cpf_valido(cpf)


@pytest.mark.parametrize("cpf", ["123.456.789-00", "111.111.111-11", "5299822472", "", "abc"])
def test_cpf_invalido(cpf):
    assert not cpf_valido(cpf)


def test_mascara_cpf_nos_logs():
    assert mascarar_cpf("529.982.247-25") == "***.982.247-**"


def linha(**campos):
    base = {"nome": "Maria Silva", "cpf": "529.982.247-25", "email_pessoal": "maria@exemplo.com",
            "gestor_email": "gestor@nimbus.local", "cargo": "Analista", "data_inicio": date(2027, 1, 10)}
    return {**base, **campos}


def test_linha_correta_nao_tem_problemas():
    assert validar_admissao(linha(), hoje=date(2026, 12, 1)) == []


def test_aponta_todos_os_problemas_da_linha():
    problemas = validar_admissao(linha(cpf="123", email_pessoal="x", data_inicio=date(2026, 11, 1)), hoje=date(2026, 12, 1))
    assert problemas == ["CPF inválido", "e-mail pessoal inválido", "data de início precisa ser futura"]
