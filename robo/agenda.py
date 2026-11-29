"""Convite de calendário (.ics) para o primeiro dia, aceito por Outlook, Gmail e afins."""
import hashlib
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from icalendar import Calendar, Event, vCalAddress, vText

from .modelos import Admissao, Conta

FUSO = ZoneInfo("America/Sao_Paulo")


def gerar_convite(admissao: Admissao, conta: Conta, organizador: str) -> bytes:
    inicio = datetime.combine(admissao.data_inicio, time(9, 0), tzinfo=FUSO)

    cal = Calendar()
    cal.add("prodid", "-//Nimbus//Robo de Onboarding//PT-BR")
    cal.add("version", "2.0")
    cal.add("method", "REQUEST")

    evento = Event()
    # UID estável (CPF + data): se o robô rodar de novo, o convite atualiza o mesmo evento em vez de duplicar.
    evento.add("uid", hashlib.sha256(f"{admissao.cpf_digitos}-{admissao.data_inicio}".encode()).hexdigest()[:32] + "@nimbus.local")
    evento.add("summary", f"Primeiro dia: boas-vindas a {admissao.primeiro_nome}")
    evento.add("dtstart", inicio)
    evento.add("dtend", inicio + timedelta(hours=1))
    evento.add("dtstamp", datetime.now(tz=FUSO))
    evento.add("location", "Recepção Nimbus (ou link enviado pelo gestor)")
    evento.add("description",
               f"Boas-vindas de {admissao.nome} ({admissao.cargo}, {admissao.departamento}).\n"
               f"Login corporativo: {conta.login}. Traga documento com foto.")
    org = vCalAddress(f"mailto:{organizador}")
    org.params["cn"] = vText("RH Nimbus")
    evento["organizer"] = org
    for email, nome, papel in [(admissao.email_pessoal, admissao.nome, "REQ-PARTICIPANT"),
                               (admissao.gestor_email, "Gestor(a)", "REQ-PARTICIPANT")]:
        participante = vCalAddress(f"mailto:{email}")
        participante.params["cn"] = vText(nome)
        participante.params["role"] = vText(papel)
        participante.params["rsvp"] = vText("TRUE")
        evento.add("attendee", participante, encode=0)
    cal.add_component(evento)
    return cal.to_ical()
