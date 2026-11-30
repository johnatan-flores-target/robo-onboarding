"""
Robô de onboarding.

Uso:
  python -m robo                       # processa dados/admissoes.xlsx
  python -m robo --planilha outra.xlsx
  python -m robo --visivel             # mostra o navegador trabalhando (precisa de tela)
  python -m robo --zerar-estado        # esquece execuções anteriores e começa do zero
  python -m robo --gravar-video        # grava a sessão do navegador em saida/videos (auditoria)

Rodar de novo retoma de onde parou: o que já foi concluído não é repetido.
"""
import argparse
import logging
import sys
from collections import Counter
from pathlib import Path

from .config import RAIZ, Config
from .executor import ATENCAO, CONCLUIDA, FALHOU, REJEITADA, executar
from .formatos import contar
from .planilha import PlanilhaInvalida, ler_admissoes
from .emails import ServicoDeEmailInacessivel
from .portal import ErroNoPortal, PortalInacessivel


def configurar_log(pasta: Path) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    formato = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S")
    raiz = logging.getLogger("robo")
    raiz.setLevel(logging.INFO)
    for handler in (logging.StreamHandler(sys.stdout), logging.FileHandler(pasta / "robo.log", encoding="utf-8")):
        handler.setFormatter(formato)
        raiz.addHandler(handler)


def main() -> int:
    parser = argparse.ArgumentParser(description="Robô de onboarding de funcionários")
    parser.add_argument("--planilha", type=Path, default=RAIZ / "dados" / "admissoes.xlsx")
    parser.add_argument("--visivel", action="store_true", help="abre o navegador com tela")
    parser.add_argument("--zerar-estado", action="store_true", help="esquece execuções anteriores")
    parser.add_argument("--gravar-video", action="store_true", help="grava a sessão do navegador em saida/videos")
    args = parser.parse_args()

    config = Config.do_ambiente()
    configurar_log(config.pasta_saida)
    if args.zerar_estado:
        (config.pasta_saida / "estado.db").unlink(missing_ok=True)
        logging.getLogger("robo").info("Estado anterior apagado: começando do zero.")
    try:
        admissoes = ler_admissoes(args.planilha)
    except PlanilhaInvalida as erro:
        print(erro, file=sys.stderr)
        return 2

    try:
        pasta_videos = config.pasta_saida / "videos" if args.gravar_video else None
        resultados = executar(admissoes, config, visivel=args.visivel, planilha=args.planilha.name, gravar_video=pasta_videos)
    except (PortalInacessivel, ErroNoPortal, ServicoDeEmailInacessivel) as erro:
        # Problema que impede o robô de começar: mensagem clara, sem rastro técnico na tela.
        logging.getLogger("robo").error(str(erro))
        return 2
    except KeyboardInterrupt:
        logging.getLogger("robo").warning("Interrompido. O que já foi feito está salvo: rode de novo para continuar.")
        return 130

    print("\nResumo")
    print(f"{'Linha':>5}  {'Status':<10} {'CPF':<15} {'Login':<18} Detalhe")
    for r in resultados:
        detalhe = f"[{r.etapa}] {r.detalhe}" if r.etapa else r.detalhe
        print(f"{r.linha:>5}  {r.status:<10} {r.cpf:<15} {r.login:<18} {detalhe}")
    total = Counter(r.status for r in resultados)
    print("\n" + ", ".join([
        contar(total[CONCLUIDA], "concluída", "concluídas"),
        f"{total[ATENCAO]} em atenção",
        contar(total[REJEITADA], "rejeitada", "rejeitadas") + " na validação",
        contar(total[FALHOU], "falha", "falhas"),
    ]) + ".")
    if total[FALHOU]:
        print("Rode de novo para tentar as que falharam: o que já foi concluído não se repete.")
    if args.gravar_video:
        print(f"Vídeo da sessão em {config.pasta_saida / 'videos'}")
    if resultados.relatorio:
        print(f"Relatório: {resultados.relatorio}")
    print(f"Contratos em {config.pasta_saida / 'contratos'}; e-mails na caixa do Mailpit (porta 8025).")
    print("Acompanhe também pelo painel: python -m robo.painel")
    return 1 if total[FALHOU] else 0


if __name__ == "__main__":
    raise SystemExit(main())
