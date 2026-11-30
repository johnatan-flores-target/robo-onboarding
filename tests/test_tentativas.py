import pytest

from robo.tentativas import com_tentativas


class Passageiro(Exception):
    pass


def test_tenta_de_novo_e_consegue():
    chamadas, esperas = [], []

    def acao():
        chamadas.append(1)
        if len(chamadas) < 3:
            raise Passageiro()
        return "ok"

    assert com_tentativas(acao, "teste", (Passageiro,), tentativas=4, espera_inicial=1, dormir=esperas.append) == "ok"
    assert len(chamadas) == 3
    # espera crescente: ~1s e depois ~2s (com até 20% de variação)
    assert 0.8 <= esperas[0] <= 1.2 and 1.6 <= esperas[1] <= 2.4


def test_desiste_depois_do_limite():
    chamadas = []

    def acao():
        chamadas.append(1)
        raise Passageiro()

    with pytest.raises(Passageiro):
        com_tentativas(acao, "teste", (Passageiro,), tentativas=3, dormir=lambda s: None)
    assert len(chamadas) == 3


def test_erro_que_nao_e_passageiro_nao_e_repetido():
    chamadas = []

    def acao():
        chamadas.append(1)
        raise ValueError("dado recusado")

    with pytest.raises(ValueError):
        com_tentativas(acao, "teste", (Passageiro,), tentativas=4, dormir=lambda s: None)
    assert len(chamadas) == 1
