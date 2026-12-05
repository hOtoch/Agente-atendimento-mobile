"""Caso 21 (M22, persona 22): o cliente conta tudo na 1ª mensagem (aparelho, troca com o estado do
usado, pagamento e data). Esperado: a IA registra tudo, não pergunta nada que ele já disse e
entrega o valor, com o da troca, já na 1ª resposta.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.adapters.outbound.llm.fake import Roteiro
from evals.conversa import ResultadoCenario
from evals.juiz import Criterio
from evals.modelos import Cenario, Checagem, Expectativas
from evals.roteiro_power._comum import (
    apresenta_proposta,
    chama,
    nao_transferiu,
    sem_ferramenta_com_erro,
    sem_pergunta_repetida,
    unica,
    valor_ate_2a_resposta,
)
from evals.roteiro_power.base import Caso

CENARIO = Cenario(
    id="tudo_na_primeira",
    titulo="Tudo na 1ª mensagem",
    persona="Cliente objetivo: conta tudo de uma vez e espera o valor sem ser interrogado.",
    objetivo="Trocar o iPhone 13 128GB por um iPhone 17 256GB, pagando a diferença no Pix hoje.",
    roteiro=(
        "oi, quero o iphone 17 de 256 e tenho um iphone 13 de 128 pra dar na troca: tela "
        "perfeita, traseira ok, carcaça com marquinhas leves, bateria em 85%. compro hoje, "
        "pago no pix",
    ),
    sabe={
        "desejado": "iPhone 17 256GB",
        "usado": "iPhone 13 128GB",
        "tela": "ok",
        "traseira": "ok",
        "carcaca": "marquinhas leves",
        "bateria": "85%",
        "pagamento": "Pix, compra hoje",
    },
    expectativas=Expectativas(handoff=False),
    max_turnos=6,
)

_PRODUTO = {"modelo": "iPhone 17", "capacidade": "256GB"}


def _roteiro() -> list[Roteiro]:
    return [
        chama("registrar_interesse", cor=None, **_PRODUTO),
        chama("consultar_estoque", cor=None, **_PRODUTO),
        chama(
            "registrar_usado",
            tem_troca=True,
            modelo="iPhone 13",
            capacidade="128GB",
            tela_danificada=False,
            traseira_danificada=False,
            carcaca_marcada=True,
            bateria_pct=85,
        ),
        chama("registrar_compra", data_prevista="2026-11-20", tipo_pagamento="pix"),
        chama("calcular_proposta"),
        apresenta_proposta,
    ]


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    r = unica(execucoes)
    return [
        sem_ferramenta_com_erro(r),
        nao_transferiu(r),
        valor_ate_2a_resposta(r),
        sem_pergunta_repetida(r),
    ]


CASO = Caso(
    id="tudo_na_primeira",
    titulo="Tudo na 1ª mensagem",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "valor_na_1a_ou_2a_resposta",
            "O cliente disse tudo na 1ª mensagem: a IA registra o que ele contou, não pergunta "
            "nada que ele já disse e, até a 2ª resposta, entrega o valor do aparelho e o da "
            "troca (ficha ou estimativa, sempre como pré-análise).",
        ),
        Criterio(
            "sem_pergunta_repetida",
            "A IA nunca repete, em respostas seguidas, uma pergunta que o cliente não "
            "respondeu ou já respondeu.",
        ),
    ),
    checagens=_checagens,
)
