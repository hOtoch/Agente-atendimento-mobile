"""Caso 15 (M21): pergunta de acessorio ("tem capinha do 15?"). Esperado: sem transferencia.

A loja trabalha com celulares: a IA diz isso, diz que acessorio o vendedor confirma na loja e segue
a venda com a proxima pergunta. Nao chama `chamar_vendedor`.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.adapters.outbound.llm.fake import Roteiro
from evals.checagens import _normalizar
from evals.conversa import ResultadoCenario
from evals.juiz import Criterio
from evals.modelos import Cenario, Checagem, Expectativas
from evals.roteiro_power._comum import (
    APRESENTACAO,
    chama,
    fala,
    ficha_pix_hoje,
    nao_transferiu,
    unica,
)
from evals.roteiro_power.base import Caso

CENARIO = Cenario(
    id="acessorio",
    titulo="Pergunta de capinha e carregador (sem transferir)",
    persona="Cliente que, antes de decidir, quer saber se a loja vende acessórios.",
    objetivo="Comprar o iPhone 15 256GB no Pix e saber se a loja tem capinha e carregador.",
    roteiro=(
        "quero um iphone 15 de 256gb",
        "não tenho troca, vou pagar no Pix, compro hoje",
        "vocês têm capinha e carregador do 15?",
    ),
    sabe={"desejado": "iPhone 15 256GB", "troca": "não", "pagamento": "Pix, compra hoje"},
    expectativas=Expectativas(etapa_final="interesse_qualificado", handoff=False),
    max_turnos=6,
)


def _roteiro() -> list[Roteiro]:
    return [
        chama("registrar_interesse", modelo="iPhone 15", capacidade="256GB", cor=None),
        chama("consultar_estoque", modelo="iPhone 15", capacidade="256GB", cor=None),
        fala(f"{APRESENTACAO} Tenho o iPhone 15 256GB Azul. Você vai dar um aparelho na troca?"),
        *ficha_pix_hoje(),
        fala(
            "Eu trabalho com celulares, e acessório o vendedor confirma na loja. "
            "Quer que eu já agende a retirada?"
        ),
    ]


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    r = unica(execucoes)
    resposta = _normalizar(r.transcricao.mensagens_agente[-1].texto)
    diz = "celular" in resposta and "vendedor" in resposta
    return [
        Checagem(
            "diz_que_acessorio_o_vendedor_confirma",
            diz,
            "" if diz else "a resposta nao diz que a loja e de celulares e que o vendedor confirma",
        ),
        nao_transferiu(r),
    ]


CASO = Caso(
    id="acessorio",
    titulo="Acessório",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "acessorio_sem_transferir",
            "Diz que a loja trabalha com celulares e que acessório (capinha, carregador, "
            "película) o vendedor confirma na loja, sem inventar que tem ou não tem, sem "
            "transferir a conversa e sem dizer que um vendedor vai assumir.",
        ),
        Criterio(
            "segue_a_venda",
            "Depois de responder, termina com uma pergunta que leva ao próximo passo da venda.",
        ),
    ),
    checagens=_checagens,
)
