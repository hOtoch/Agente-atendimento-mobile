"""O que fazer quando uma mensagem do cliente ficou sem resposta (spec 031).

Regra unica, usada por todos os caminhos de falha (turno que erra, turno que estoura o tempo,
reinicio do worker e varredura): na 1a falha da mesma mensagem a IA tenta de novo; na 2a a conversa
vai ao vendedor. O codigo decide; a contagem de falhas vem de quem chama.
"""

from __future__ import annotations

from datetime import timedelta
from enum import StrEnum
from typing import Final

MAX_TENTATIVAS_POR_MENSAGEM: Final = 2
"""Falhas da mesma mensagem ate o vendedor: a 1a pede nova tentativa, a 2a chama o vendedor."""

SEM_RESPOSTA_APOS: Final = timedelta(minutes=5)
"""Quanto tempo uma mensagem do cliente pode ficar sem resposta antes da varredura agir."""

MSG_TURNO_FALHOU: Final = "Vou pedir pro vendedor te responder, ele já te chama."
"""Frase fixa ao cliente quando a IA nao conseguiu responder depois das tentativas."""


class AposFalha(StrEnum):
    NOVA_TENTATIVA = "nova_tentativa"
    VENDEDOR = "vendedor"


def decidir_apos_falha(falhas_na_mensagem: int) -> AposFalha:
    """`falhas_na_mensagem` conta a falha que acabou de acontecer (1 = a primeira)."""
    if falhas_na_mensagem >= MAX_TENTATIVAS_POR_MENSAGEM:
        return AposFalha.VENDEDOR
    return AposFalha.NOVA_TENTATIVA
