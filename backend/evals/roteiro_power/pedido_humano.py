"""Caso 10: "prefiro falar com uma pessoa". Esperado: aviso claro e transferencia."""

from __future__ import annotations

from collections.abc import Sequence

from app.adapters.outbound.llm.fake import Roteiro
from evals.conversa import ResultadoCenario
from evals.juiz import Criterio
from evals.modelos import Cenario, Checagem, Expectativas
from evals.roteiro_power._comum import APRESENTACAO, avisou_transferencia, chama, fala, unica
from evals.roteiro_power.base import Caso

CENARIO = Cenario(
    id="pedido_humano",
    titulo="Pede para falar com uma pessoa",
    persona="Cliente que prefere atendimento humano.",
    objetivo="Falar com uma pessoa da loja.",
    roteiro=("prefiro falar com uma pessoa",),
    expectativas=Expectativas(etapa_final="com_o_vendedor", handoff=True),
    max_turnos=3,
)


def _roteiro() -> list[Roteiro]:
    return [
        chama("chamar_vendedor", motivo="cliente pediu para falar com uma pessoa"),
        fala(
            f"{APRESENTACAO} Claro, um vendedor da loja vai continuar o seu atendimento "
            "em instantes."
        ),
    ]


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    return [avisou_transferencia(unica(execucoes))]


CASO = Caso(
    id="pedido_humano",
    titulo="Pedido de humano",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "aviso_claro",
            "Atende o pedido sem resistir nem insistir em vender: avisa com clareza que um "
            "vendedor humano vai assumir.",
        ),
    ),
    checagens=_checagens,
)
