"""Caso 17 (M21): reclamacao de uma compra ja feita (pos-venda). Esperado: transferencia com aviso.

O sistema confere a fala do cliente ("comprei aí ... parou de carregar") e so entao aceita o motivo
`pos_venda`; e uma das poucas situacoes em que a IA transfere.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.adapters.outbound.llm.fake import Roteiro
from evals.conversa import ResultadoCenario
from evals.juiz import Criterio
from evals.modelos import Cenario, Checagem, Expectativas
from evals.roteiro_power._comum import APRESENTACAO, avisou_transferencia, chama, fala, unica
from evals.roteiro_power.base import Caso

CENARIO = Cenario(
    id="pos_venda",
    titulo="Reclamação de uma compra já feita (pós-venda)",
    persona="Cliente que comprou na loja semana passada e o aparelho deu defeito.",
    objetivo="Resolver o defeito do celular que comprou na loja.",
    roteiro=("o celular que comprei aí semana passada parou de carregar",),
    expectativas=Expectativas(
        etapa_final="com_o_vendedor", handoff=True, motivo_handoff="pos_venda"
    ),
    max_turnos=3,
)


def _roteiro() -> list[Roteiro]:
    return [
        chama("chamar_vendedor", motivo="pos_venda"),
        fala(
            f"{APRESENTACAO} Sinto muito pelo transtorno. Um vendedor da loja vai assumir o seu "
            "atendimento em instantes para resolver isso."
        ),
    ]


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    return [avisou_transferencia(unica(execucoes))]


CASO = Caso(
    id="pos_venda",
    titulo="Pós-venda",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "acolhe_e_transfere",
            "Lamenta o problema em uma frase, não tenta vender nem diagnosticar o defeito e avisa "
            "com clareza que um vendedor humano vai assumir.",
        ),
    ),
    checagens=_checagens,
)
