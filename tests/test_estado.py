from robo.estado import Estado


def test_salva_e_recupera_por_cpf(tmp_path):
    estado = Estado(tmp_path / "estado.db", segredo="segredo-de-teste")
    reg = estado.obter("52998224725", linha=2)
    assert reg.status == "pendente"
    reg.login, reg.boas_vindas_em = "ana.rocha", "2026-12-01T10:00:00+00:00"
    estado.salvar(reg)

    outra = Estado(tmp_path / "estado.db", segredo="segredo-de-teste").obter("52998224725", linha=2)
    assert outra.login == "ana.rocha" and outra.boas_vindas_em


def test_cpf_nao_fica_gravado_no_arquivo(tmp_path):
    estado = Estado(tmp_path / "estado.db", segredo="segredo-de-teste")
    estado.salvar(estado.obter("52998224725", linha=2))
    estado.fechar()
    assert b"52998224725" not in (tmp_path / "estado.db").read_bytes()


def test_segredo_diferente_gera_chave_diferente(tmp_path):
    a = Estado(tmp_path / "a.db", segredo="um").chave("52998224725")
    b = Estado(tmp_path / "b.db", segredo="outro").chave("52998224725")
    assert a != b
