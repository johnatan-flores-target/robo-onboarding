"""
Executa o onboarding de cada admissão, etapa por etapa, com estado salvo e novas tentativas.

Garantias:
- Retomada: cada etapa concluída fica gravada em saida/estado.db na hora. Rodar de novo pula o
  que já deu certo (inclusive e-mails já enviados) e continua de onde parou.
- Sem duplicidade: o CPF é consultado no portal antes de qualquer cadastro.
- Falhas passageiras (portal instável, e-mail fora do ar por instantes) ganham novas tentativas
  com espera crescente; erros definitivos vão direto para o relatório.
- Credenciais nunca se perdem: se o robô criou a conta mas não conseguiu entregar a senha, na
  próxima execução gera uma nova pelo portal. Contas que já existiam antes do robô não têm a
  senha alterada: a linha fica em "atenção" para alguém verificar.
- Uma linha com problema nunca derruba as demais.
"""
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo
from email.message import EmailMessage
from pathlib import Path

from playwright.sync_api import TimeoutError as TempoEsgotado
from playwright.sync_api import sync_playwright

from .agenda import gerar_convite
from .config import Config
from .contrato import gerar_contrato
from .emails import PASSAGEIRAS_SMTP, EnviadorSmtp, email_boas_vindas, email_credenciais
from .estado import Estado, agora
from .modelos import Admissao
from .portal import PortalIdentidade, PortalIndisponivel
from .relatorio import gerar_relatorio
from .tentativas import com_tentativas
from .validacao import validar_admissao

log = logging.getLogger("robo")

CONCLUIDA, REJEITADA, FALHOU, ATENCAO = "concluída", "rejeitada", "falhou", "atenção"
PASSAGEIRAS_PORTAL = (PortalIndisponivel, TempoEsgotado)
FUSO = ZoneInfo("America/Sao_Paulo")  # o servidor costuma estar em UTC; o RH lê no horário local


@dataclass
class Resultado:
    linha: int
    nome: str
    cpf: str            # sempre mascarado
    status: str
    etapa: str = ""     # onde parou, quando não concluiu
    detalhe: str = ""
    login: str = ""


class Execucao(list):
    """Os resultados da execução (é uma lista deles), mais o id no histórico e o relatório gerado."""
    id: int | None = None
    relatorio: Path | None = None
    interrompida: bool = False


def executar(
    admissoes: list[Admissao],
    config: Config,
    enviar: Callable[[EmailMessage], None] | None = None,
    visivel: bool = False,
    hoje: date | None = None,
    dormir: Callable[[float], None] | None = None,
    planilha: str = "admissoes.xlsx",
    gravar_video: Path | None = None,
) -> Execucao:
    enviar = enviar or EnviadorSmtp(config.smtp_host, config.smtp_porta)
    # Verificação prévia do e-mail: não dá para criar contas e descobrir depois que as
    # credenciais não podem ser enviadas.
    if hasattr(enviar, "verificar"):
        enviar.verificar()

    estado = Estado(config.pasta_saida / "estado.db", config.segredo_estado)
    extras = {"dormir": dormir} if dormir else {}

    def no_portal(acao, descricao):
        return com_tentativas(acao, descricao, PASSAGEIRAS_PORTAL, config.tentativas, config.espera_inicial, **extras)

    def enviar_com_tentativas(mensagem, descricao):
        com_tentativas(lambda: enviar(mensagem), descricao, PASSAGEIRAS_SMTP, config.tentativas, config.espera_inicial, **extras)

    resultados = Execucao()
    vistos: dict[str, int] = {}
    iniciada = datetime.now(FUSO)
    resultados.id = estado.iniciar_execucao(planilha)
    resultados.interrompida = True  # vira False só se o laço terminar

    with sync_playwright() as p:
        # Gravando, as ações ficam um pouco mais lentas para o vídeo ser acompanhável.
        lento = 250 if visivel else (350 if gravar_video else 0)
        navegador = p.chromium.launch(headless=not visivel, slow_mo=lento)
        # Gravação da sessão do navegador (auditoria): prova o que o robô fez em cada tela.
        contexto = navegador.new_context(
            viewport={"width": 1100, "height": 720},
            **({"record_video_dir": str(gravar_video), "record_video_size": {"width": 1100, "height": 720}} if gravar_video else {}),
        )
        try:
            portal = PortalIdentidade(contexto.new_page(), config.portal_url)
            portal.entrar(config.portal_usuario, config.portal_senha)
            log.info("Login no portal feito. %d admissões na planilha.", len(admissoes))

            for adm in admissoes:
                res = Resultado(adm.linha, adm.nome, adm.cpf_mascarado, status=FALHOU)
                resultados.append(res)

                problemas = validar_admissao(adm.__dict__, hoje=hoje)
                if adm.cpf_digitos in vistos:
                    problemas.append(f"CPF repetido na planilha (já está na linha {vistos[adm.cpf_digitos]})")
                vistos.setdefault(adm.cpf_digitos, adm.linha)
                if problemas:
                    res.status, res.etapa, res.detalhe = REJEITADA, "validação", "; ".join(problemas)
                    log.warning("Linha %d (%s) rejeitada: %s", adm.linha, adm.cpf_mascarado, res.detalhe)
                    continue

                _processar(adm, res, estado, portal, no_portal, enviar_com_tentativas, config)
            resultados.interrompida = False
        finally:
            # Mesmo com Ctrl+C: fecha o navegador, gera o relatório do que foi feito até ali e
            # registra a execução no histórico. O trabalho em si já está gravado etapa a etapa.
            contexto.close()  # fecha antes do navegador para o vídeo, se houver, ser finalizado
            navegador.close()
            try:
                resultados.relatorio = gerar_relatorio(resultados, config.pasta_saida / "relatorios", planilha,
                                                       iniciada, datetime.now(FUSO), resultados.interrompida)
            except Exception as erro:  # noqa: BLE001 - relatório é complemento; não esconde o erro principal
                log.error("Não foi possível gerar o relatório: %s", erro)
            estado.finalizar_execucao(resultados.id, resultados, resultados.interrompida,
                                      str(resultados.relatorio) if resultados.relatorio else None)
            estado.fechar()
    return resultados


def _processar(adm: Admissao, res: Resultado, estado: Estado, portal: PortalIdentidade,
               no_portal, enviar_com_tentativas, config: Config) -> None:
    reg = estado.obter(adm.cpf_digitos, adm.linha)
    reg.linha, reg.nome, reg.cpf_mascarado = adm.linha, adm.nome, adm.cpf_mascarado  # para o painel
    if reg.status == CONCLUIDA:
        res.status, res.login, res.detalhe = CONCLUIDA, reg.login or "", "já concluída em execução anterior"
        return

    feito: list[str] = []
    etapa = "conta"
    try:
        # 1. Conta: consulta antes de criar. A marca "criando_conta" vai para o estado ANTES do
        #    cadastro: se o robô cair entre o envio e a gravação, a próxima execução sabe que a
        #    conta encontrada no portal foi criada por ele.
        conta = no_portal(lambda: portal.buscar_por_cpf(adm.cpf), "Consulta ao portal")
        if conta is None:
            reg.criando_conta = 1
            estado.salvar(reg)
            conta = no_portal(lambda: portal.criar_conta(adm), f"Cadastro da linha {adm.linha}")
            reg.conta_criada_pelo_robo = 1
            feito.append("conta criada")
        elif reg.criando_conta or reg.conta_criada_pelo_robo:
            reg.conta_criada_pelo_robo = 1
            feito.append("conta retomada")
        reg.criando_conta = 0
        reg.login, reg.email_corporativo = conta.login, conta.email
        res.login = conta.login
        estado.salvar(reg)

        # 2. Contrato (refeito só se não existir)
        etapa = "contrato"
        if not reg.contrato or not Path(reg.contrato).exists():
            reg.contrato = str(gerar_contrato(adm, conta, config.pasta_saida / "contratos"))
            estado.salvar(reg)

        # 3. Convite (barato e com identificador estável: pode ser gerado de novo)
        etapa = "agenda"
        convite = gerar_convite(adm, conta, organizador=config.remetente)

        # 4. Boas-vindas, uma única vez
        etapa = "e-mail de boas-vindas"
        if not reg.boas_vindas_em:
            enviar_com_tentativas(email_boas_vindas(adm, conta, Path(reg.contrato), convite, config.remetente),
                                  f"Boas-vindas da linha {adm.linha}")
            reg.boas_vindas_em = agora()
            estado.salvar(reg)
            feito.append("boas-vindas enviadas")

        # 5. Credenciais, uma única vez
        etapa = "credenciais"
        if not reg.credenciais_em:
            if not reg.conta_criada_pelo_robo:
                res.status, res.etapa = ATENCAO, "credenciais"
                res.detalhe = "conta já existia antes do robô: senha não alterada, confirme o acesso com a TI"
                reg.status, reg.ultimo_erro = ATENCAO, res.detalhe
                estado.salvar(reg)
                log.warning("Linha %d (%s): %s", adm.linha, adm.cpf_mascarado, res.detalhe)
                return
            if conta.senha_temporaria is None:
                # Criada pelo robô numa execução anterior, mas a senha nunca chegou: gera outra.
                conta = no_portal(lambda: portal.gerar_nova_senha(adm.cpf), f"Nova senha da linha {adm.linha}")
                feito.append("nova senha gerada")
            enviar_com_tentativas(email_credenciais(adm, conta, config.remetente), f"Credenciais da linha {adm.linha}")
            reg.credenciais_em = agora()
            feito.append("credenciais enviadas")

        reg.status, reg.ultimo_erro = CONCLUIDA, None
        estado.salvar(reg)
        res.status, res.etapa, res.detalhe = CONCLUIDA, "", ", ".join(feito) or "nada pendente"
        log.info("Linha %d: onboarding de %s concluído (%s).", adm.linha, conta.login, res.detalhe)

    # Captura ampla de propósito: qualquer erro numa linha é registrado com a etapa e o print
    # da tela, e o robô segue para a próxima. Ctrl+C (KeyboardInterrupt) não é capturado aqui.
    except Exception as erro:  # noqa: BLE001
        res.status, res.etapa, res.detalhe = FALHOU, etapa, f"{type(erro).__name__}: {erro}"
        reg.status, reg.ultimo_erro = FALHOU, f"[{etapa}] {res.detalhe}"
        estado.salvar(reg)
        log.error("Linha %d (%s) falhou na etapa %s: %s", adm.linha, adm.cpf_mascarado, etapa, res.detalhe)
        pasta_erros = config.pasta_saida / "erros"
        pasta_erros.mkdir(parents=True, exist_ok=True)
        try:
            portal.print_da_tela(pasta_erros / f"linha{adm.linha}-{etapa.replace(' ', '-')}.png")
        except Exception:  # noqa: BLE001 - o print é ajuda extra; nunca derruba o robô
            pass
