"""
Montagem e envio dos e-mails. São dois, de propósito:
- boas-vindas (contrato e convite em anexo) vai para o funcionário com o gestor em cópia;
- credenciais (login e senha temporária) vai só para o funcionário, separado, para a senha
  não circular junto com o restante (encaminhamentos, impressões).
"""
import smtplib
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from html import escape
from pathlib import Path

from .formatos import data_curta
from .modelos import Admissao, Conta

PASSAGEIRAS_SMTP = (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError, ConnectionError, TimeoutError)


def _nova_mensagem(remetente: str) -> EmailMessage:
    """Date e Message-ID: sem eles, servidores reais tendem a tratar a mensagem como suspeita."""
    msg = EmailMessage()
    msg["From"] = f"RH Nimbus <{remetente}>"
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=remetente.split("@")[-1])
    return msg


TIPO_DOCX = ("application", "vnd.openxmlformats-officedocument.wordprocessingml.document")


def email_boas_vindas(admissao: Admissao, conta: Conta, contrato: Path, convite: bytes, remetente: str) -> EmailMessage:
    msg = _nova_mensagem(remetente)
    msg["To"] = admissao.email_pessoal
    msg["Cc"] = admissao.gestor_email
    msg["Subject"] = f"Bem-vindo(a) à Nimbus, {admissao.primeiro_nome}!"
    texto = (
        f"Olá, {admissao.primeiro_nome}!\n\n"
        f"Que bom ter você na Nimbus como {admissao.cargo}, no time de {admissao.departamento}.\n"
        f"Seu primeiro dia é {data_curta(admissao.data_inicio)}, às 9h.\n\n"
        f"Seu login corporativo é {conta.login} ({conta.email}). "
        "A senha de acesso chega em um e-mail separado.\n\n"
        "Em anexo: seu contrato para leitura e o convite do primeiro dia.\n\n"
        "Até breve!\nRH Nimbus"
    )
    msg.set_content(texto)
    msg.add_alternative(f"""\
<html><body style="font-family:Segoe UI,Arial,sans-serif;color:#1b1b1b">
  <h2 style="color:#1f4e79">Bem-vindo(a) à Nimbus, {escape(admissao.primeiro_nome)}!</h2>
  <p>Que bom ter você como <b>{escape(admissao.cargo)}</b>, no time de <b>{escape(admissao.departamento)}</b>.</p>
  <p>Seu primeiro dia é <b>{data_curta(admissao.data_inicio)}</b>, às 9h.</p>
  <p>Login corporativo: <b>{escape(conta.login)}</b> ({escape(conta.email)}).<br>
     A senha de acesso chega em um e-mail separado.</p>
  <p>Em anexo: seu contrato para leitura e o convite do primeiro dia.</p>
  <p>Até breve!<br>RH Nimbus</p>
</body></html>""", subtype="html")
    msg.add_attachment(contrato.read_bytes(), maintype=TIPO_DOCX[0], subtype=TIPO_DOCX[1], filename=contrato.name)
    msg.add_attachment(convite, maintype="text", subtype="calendar", filename="primeiro-dia.ics", params={"method": "REQUEST"})
    return msg


def email_credenciais(admissao: Admissao, conta: Conta, remetente: str) -> EmailMessage:
    if not conta.senha_temporaria:
        raise ValueError("Conta sem senha temporária: não há credenciais para enviar.")
    msg = _nova_mensagem(remetente)
    msg["To"] = admissao.email_pessoal
    msg["Subject"] = "Seu acesso à Nimbus"
    msg.set_content(
        f"Olá, {admissao.primeiro_nome}.\n\n"
        f"Login: {conta.login}\nSenha temporária: {conta.senha_temporaria}\n\n"
        "A troca da senha é obrigatória no primeiro acesso. Não compartilhe este e-mail.\n\nRH Nimbus"
    )
    return msg


class ServicoDeEmailInacessivel(Exception):
    pass


class EnviadorSmtp:
    def __init__(self, host: str, porta: int):
        self.host, self.porta = host, porta

    def verificar(self) -> None:
        """Verificação prévia: confirma que o servidor responde ANTES de o robô criar qualquer conta."""
        try:
            with smtplib.SMTP(self.host, self.porta, timeout=10) as smtp:
                smtp.noop()
        except OSError as erro:
            raise ServicoDeEmailInacessivel(
                f"Servidor de e-mail inacessível em {self.host}:{self.porta}. "
                "Nenhuma conta foi criada. Suba o Mailpit com: docker compose up -d mailpit"
            ) from erro

    def __call__(self, mensagem: EmailMessage) -> None:
        with smtplib.SMTP(self.host, self.porta, timeout=15) as smtp:
            smtp.send_message(mensagem)
