from datetime import date

from docx import Document
from icalendar import Calendar

from robo.agenda import gerar_convite
from robo.contrato import gerar_contrato
from robo.emails import email_boas_vindas, email_credenciais
from robo.formatos import data_extenso, reais
from robo.modelos import Admissao, Conta

ADM = Admissao(linha=2, nome="Ana Beatriz Rocha", cpf="529.982.247-25", email_pessoal="ana@exemplo.com",
               cargo="Engenheira de Dados", departamento="Tecnologia", gestor_email="gestor.tecnologia@nimbus.local",
               data_inicio=date(2027, 1, 11), salario=9876.5)
CONTA = Conta(login="ana.rocha", email="ana.rocha@nimbus.local", senha_temporaria="Abc123def456")


def test_formatos_brasileiros():
    assert reais(9876.5) == "R$ 9.876,50"
    assert reais(1234567) == "R$ 1.234.567,00"
    assert data_extenso(date(2027, 3, 1)) == "1 de março de 2027"


def test_contrato_tem_os_dados_da_admissao(tmp_path):
    caminho = gerar_contrato(ADM, CONTA, tmp_path, emitido_em=date(2026, 12, 1))
    assert caminho.name == "contrato-ana.rocha.docx"
    doc = Document(caminho)
    texto = "\n".join(p.text for p in doc.paragraphs)
    celulas = " | ".join(c.text for linha in doc.tables[0].rows for c in linha.cells)
    assert "Ana Beatriz Rocha" in texto and "529.982.247-25" in texto
    assert "11 de janeiro de 2027" in texto and "R$ 9.876,50" in texto
    assert "Engenheira de Dados" in celulas and "ana.rocha" in celulas
    assert "Abc123def456" not in texto + celulas  # a senha nunca vai para o contrato


def test_convite_do_primeiro_dia():
    cal = Calendar.from_ical(gerar_convite(ADM, CONTA, organizador="rh@nimbus.local"))
    evento = next(c for c in cal.walk() if c.name == "VEVENT")
    inicio = evento.decoded("dtstart")
    assert (inicio.date(), inicio.hour) == (date(2027, 1, 11), 9)
    assert str(inicio.tzinfo) == "America/Sao_Paulo"
    participantes = {str(a) for a in evento.get("attendee")}
    assert participantes == {"mailto:ana@exemplo.com", "mailto:gestor.tecnologia@nimbus.local"}


def test_convite_mantem_o_mesmo_id_ao_ser_gerado_de_novo():
    """Rodar o robô de novo atualiza o mesmo evento na agenda em vez de criar outro."""
    uid = lambda: next(c for c in Calendar.from_ical(gerar_convite(ADM, CONTA, "rh@nimbus.local")).walk() if c.name == "VEVENT")["uid"]
    assert uid() == uid()


def test_boas_vindas_tem_anexos_e_nao_tem_senha(tmp_path):
    contrato = gerar_contrato(ADM, CONTA, tmp_path)
    msg = email_boas_vindas(ADM, CONTA, contrato, gerar_convite(ADM, CONTA, "rh@nimbus.local"), "rh@nimbus.local")
    assert msg["To"] == "ana@exemplo.com" and msg["Cc"] == "gestor.tecnologia@nimbus.local"
    assert sorted(a.get_filename() for a in msg.iter_attachments()) == ["contrato-ana.rocha.docx", "primeiro-dia.ics"]
    assert "Abc123def456" not in msg.as_string()


def test_credenciais_vao_separadas_e_so_para_o_funcionario():
    msg = email_credenciais(ADM, CONTA, "rh@nimbus.local")
    assert msg["To"] == "ana@exemplo.com" and msg["Cc"] is None
    assert "Abc123def456" in msg.get_content()


def test_senha_nao_aparece_na_representacao_da_conta():
    assert "Abc123def456" not in repr(CONTA)  # protege contra vazamento em logs


def test_concordancia_no_resumo():
    from robo.formatos import contar
    assert contar(1, "concluída", "concluídas") == "1 concluída"
    assert contar(0, "concluída", "concluídas") == "0 concluídas"
    assert contar(2, "falha", "falhas") == "2 falhas"
