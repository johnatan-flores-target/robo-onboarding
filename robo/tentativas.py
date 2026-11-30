"""Novas tentativas com espera crescente (backoff exponencial) para falhas passageiras."""
import logging
import random
import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")
log = logging.getLogger("robo")


def com_tentativas(
    acao: Callable[[], T],
    descricao: str,
    passageiras: tuple[type[BaseException], ...],
    tentativas: int = 4,
    espera_inicial: float = 1.0,
    dormir: Callable[[float], None] = time.sleep,
) -> T:
    """
    Executa `acao`; se falhar com um erro passageiro, espera e tenta de novo, dobrando a espera
    a cada vez (1s, 2s, 4s...). Um pouco de variação aleatória evita que vários robôs batam no
    sistema exatamente no mesmo instante. Erros que não são passageiros sobem na hora:
    tentar de novo um dado recusado não resolve nada.
    """
    for numero in range(1, tentativas + 1):
        try:
            return acao()
        except passageiras as erro:
            if numero == tentativas:
                raise
            espera = espera_inicial * 2 ** (numero - 1) * random.uniform(0.8, 1.2)
            log.warning("%s falhou (%s); tentativa %d de %d em %.1fs.", descricao, type(erro).__name__, numero + 1, tentativas, espera)
            dormir(espera)
    raise AssertionError("inalcançável")
