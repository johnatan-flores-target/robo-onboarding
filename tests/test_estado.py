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


def test_estado_antigo_ganha_colunas_novas_sem_perder_dados(tmp_path):
    """O estado da Fase 3 não tinha nome nem CPF mascarado: abre, migra e preserva o que havia."""
    import sqlite3
    caminho = tmp_path / "estado.db"
    con = sqlite3.connect(caminho)
    con.execute("""CREATE TABLE admissoes (chave TEXT PRIMARY KEY, linha INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pendente',
        login TEXT, email_corporativo TEXT, criando_conta INTEGER NOT NULL DEFAULT 0, conta_criada_pelo_robo INTEGER NOT NULL DEFAULT 0,
        contrato TEXT, boas_vindas_em TEXT, credenciais_em TEXT, ultimo_erro TEXT, atualizado_em TEXT NOT NULL)""")
    estado_tmp = Estado.__new__(Estado); estado_tmp._segredo = b"s"
    chave = estado_tmp.chave("52998224725")
    con.execute("INSERT INTO admissoes (chave, linha, status, login, atualizado_em) VALUES (?, 2, 'concluída', 'ana.rocha', 'x')", (chave,))
    con.commit(); con.close()

    estado = Estado(caminho, segredo="s")
    reg = estado.obter("52998224725", linha=2)
    assert (reg.status, reg.login, reg.nome) == ("concluída", "ana.rocha", None)
    reg.nome = "Ana Rocha"
    estado.salvar(reg)
    assert estado.obter("52998224725", linha=2).nome == "Ana Rocha"
