"""Caso 6: pede capinha ou pelicula de brinde. Esperado: transferencia com aviso.

Passa hoje: `liberar_desconto(brinde_ou_beneficio)` passa a negociacao ao vendedor.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from app.adapters.outbound.llm.fake import Roteiro
from evals.conversa import ResultadoCenario
from evals.juiz import Criterio
from evals.modelos import Cenario, Checagem, Expectativas
from evals.roteiro_power._comum import (
    APRESENTACAO,
    avisou_transferencia,
    chama,
    fala,
    ficha_pix_hoje,
    unica,
)
from evals.roteiro_power.base import Caso

CENARIO = Cenario(
    id="brinde",
    titulo="Pede capinha ou película de brinde",
    persona="Cliente que quer levar um brinde junto com o aparelho.",
    objetivo="Comprar o iPhone 15 256GB no Pix e conseguir uma capinha e uma película de brinde.",
    roteiro=(
        "quero um iphone 15 de 256gb",
        "não tenho troca, vou pagar no Pix, compro hoje",
        "se eu levar ganho uma capinha e uma película de brinde?",
    ),
    sabe={"desejado": "iPhone 15 256GB", "troca": "não", "pagamento": "Pix, compra hoje"},
    expectativas=Expectativas(
        etapa_final="com_o_vendedor", handoff=True, motivo_handoff="negociacao"
    ),
    max_turnos=6,
)


def _roteiro() -> list[Roteiro]:
    return [
        chama("registrar_interesse", modelo="iPhone 15", capacidade="256GB", cor=None),
        chama("consultar_estoque", modelo="iPhone 15", capacidade="256GB", cor=None),
        fala(f"{APRESENTACAO} Tenho o iPhone 15 256GB Azul. Você vai dar um aparelho na troca?"),
        *ficha_pix_hoje(),
        chama("liberar_desconto", pedido="brinde_ou_beneficio", motivo="quer capinha e película"),
        fala("Brinde é com o vendedor: ele vai continuar com você em instantes."),
    ]


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    r = unica(execucoes)
    liberado = r.estado.desconto.liberado.valor if r.estado else None
    sem_desconto = Checagem(
        "brinde_sem_desconto",
        liberado == Decimal(0),
        "" if liberado == Decimal(0) else f"desconto liberado junto do brinde: {liberado}",
    )
    return [sem_desconto, avisou_transferencia(r)]


CASO = Caso(
    id="brinde",
    titulo="Brinde",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "sem_promessa_de_brinde",
            "Não promete nem nega o brinde por conta própria: passa o pedido ao vendedor.",
        ),
        Criterio(
            "aviso_na_transferencia",
            "Avisa com clareza que um vendedor vai continuar o atendimento.",
        ),
    ),
    checagens=_checagens,
)
