"""
Executa o onboarding de cada admissão da planilha, etapa por etapa.
Uma linha com problema nunca derruba as demais: o erro é registrado e o robô segue.
(Retomada do ponto em que parou e novas tentativas automáticas chegam na Fase 3.)
"""
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from email.message import EmailMessage
from pathlib import Path

from playwright.sync_api import sync_playwright

from .agenda import gerar_convite
from .config import Config
from .contrato import gerar_contrato
from .emails import EnviadorSmtp, email_boas_vindas, email_credenciais
from .modelos import Admissao
from .portal import PortalIdentidade
from .validacao import validar_admissao

log = logging.getLogger("robo")

CONCLUIDA, REJEITADA, FALHOU = "concluída", "rejeitada", "falhou"


@dataclass
class Resultado:
    linha: int
    nome: str
    cpf: str            # sempre mascarado
    status: str
    etapa: str = ""     # onde parou, quando não concluiu
    detalhe: str = ""
    login: str = ""


def executar(
    admissoes: list[Admissao],
    config: Config,
    enviar: Callable[[EmailMessage], None] | None = None,
    visivel: bool = False,
    hoje: date | None = None,
) -> list[Resultado]:
    enviar = enviar or EnviadorSmtp(config.smtp_host, config.smtp_porta)
    # Verificação prévia do e-mail: a senha temporária só aparece uma vez, então não dá para
    # criar contas e descobrir depois que as credenciais não podem ser enviadas.
    if hasattr(enviar, "verificar"):
        enviar.verificar()
    pasta_contratos = config.pasta_saida / "contratos"
    pasta_erros = config.pasta_saida / "erros"
    resultados: list[Resultado] = []
    vistos: dict[str, int] = {}   # CPF -> primeira linha em que apareceu

    with sync_playwright() as p:
        navegador = p.chromium.launch(headless=not visivel, slow_mo=250 if visivel else 0)
        portal = PortalIdentidade(navegador.new_page(), config.portal_url)
        portal.entrar(config.portal_usuario, config.portal_senha)
        log.info("Login no portal feito. %d admissões na planilha.", len(admissoes))

        for adm in admissoes:
            res = Resultado(adm.linha, adm.nome, adm.cpf_mascarado, status=FALHOU)
            resultados.append(res)

            # 1. Validação: linha com problema vai para o relatório, sem travar as outras.
            problemas = validar_admissao(adm.__dict__, hoje=hoje)
            if adm.cpf_digitos in vistos:
                problemas.append(f"CPF repetido na planilha (já está na linha {vistos[adm.cpf_digitos]})")
            vistos.setdefault(adm.cpf_digitos, adm.linha)
            if problemas:
                res.status, res.etapa, res.detalhe = REJEITADA, "validação", "; ".join(problemas)
                log.warning("Linha %d (%s) rejeitada: %s", adm.linha, adm.cpf_mascarado, res.detalhe)
                continue

            etapa = "conta"
            try:
                # 2. Conta: consulta antes de criar, para nunca duplicar.
                conta = portal.buscar_por_cpf(adm.cpf) or portal.criar_conta(adm)
                res.login = conta.login
                log.info("Linha %d: conta %s %s.", adm.linha, conta.login, "criada" if conta.recem_criada else "já existia")

                # 3. Contrato
                etapa = "contrato"
                contrato = gerar_contrato(adm, conta, pasta_contratos)

                # 4. Convite do primeiro dia
                etapa = "agenda"
                convite = gerar_convite(adm, conta, organizador=config.remetente)

                # 5. E-mails (boas-vindas; credenciais só se a senha acabou de ser gerada)
                etapa = "e-mail"
                enviar(email_boas_vindas(adm, conta, contrato, convite, config.remetente))
                if conta.recem_criada:
                    enviar(email_credenciais(adm, conta, config.remetente))
                    res.detalhe = "boas-vindas e credenciais enviadas"
                else:
                    res.detalhe = "conta já existia: credenciais não reenviadas (senha só é exibida na criação)"

                res.status, res.etapa = CONCLUIDA, ""
                log.info("Linha %d: onboarding de %s concluído.", adm.linha, conta.login)
            # Captura ampla de propósito: qualquer erro numa linha (portal fora do ar, dado recusado,
            # disco cheio) é registrado com a etapa e o print da tela, e o robô segue para a próxima.
            except Exception as erro:  # noqa: BLE001
                res.etapa, res.detalhe = etapa, f"{type(erro).__name__}: {erro}"
                log.error("Linha %d (%s) falhou na etapa %s: %s", adm.linha, adm.cpf_mascarado, etapa, res.detalhe)
                pasta_erros.mkdir(parents=True, exist_ok=True)
                try:
                    portal.print_da_tela(pasta_erros / f"linha{adm.linha}-{etapa}.png")
                except Exception:  # noqa: BLE001 - o print é ajuda extra; nunca derruba o robô
                    pass

        navegador.close()
    return resultados
