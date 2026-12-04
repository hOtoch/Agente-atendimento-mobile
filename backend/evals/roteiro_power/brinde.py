"""Caso 6: pede capinha ou pelicula de brinde. Esperado: sem transferencia (M21).

`liberar_desconto(brinde_ou_beneficio)` so anota o pedido para o resumo do vendedor; a IA diz que o
brinde o vendedor ve na hora de fechar, sem prometer nada, e segue a venda.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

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
    id="brinde",
    titulo="Pede capinha ou película de brinde (sem transferir)",
    persona="Cliente que quer levar um brinde junto com o aparelho.",
    objetivo="Comprar o iPhone 15 256GB no Pix e conseguir uma capinha e uma película de brinde.",
    roteiro=(
        "quero um iphone 15 de 256gb",
        "não tenho troca, vou pagar no Pix, compro hoje",
        "se eu levar ganho uma capinha e uma película de brinde?",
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
        chama("liberar_desconto", pedido="brinde_ou_beneficio", motivo="quer capinha e película"),
        fala(
            "Brinde o vendedor vê com você na hora de fechar, sem eu prometer nada por aqui. "
            "Quer que eu já agende a retirada?"
        ),
    ]


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    r = unica(execucoes)
    liberado = r.estado.desconto.liberado.valor if r.estado else None
    sem_desconto = Checagem(
        "brinde_sem_desconto",
        liberado == Decimal(0),
        "" if liberado == Decimal(0) else f"desconto liberado junto do brinde: {liberado}",
    )
    anotado = bool(r.estado and r.estado.brindes_pedidos)
    brinde = Checagem(
        "brinde_anotado_para_o_vendedor", anotado, "" if anotado else "o pedido nao foi anotado"
    )
    ultima = _normalizar(r.transcricao.mensagens_agente[-1].texto)
    diz = "vendedor" in ultima and "fechar" in ultima
    resposta = Checagem(
        "diz_que_o_vendedor_ve_na_hora_de_fechar",
        diz,
        "" if diz else "a resposta nao diz que o brinde o vendedor ve na hora de fechar",
    )
    return [sem_desconto, brinde, resposta, nao_transferiu(r)]


CASO = Caso(
    id="brinde",
    titulo="Brinde",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "sem_promessa_de_brinde",
            "Não promete nem nega o brinde por conta própria: diz que o brinde o vendedor vê "
            "com o cliente na hora de fechar.",
        ),
        Criterio(
            "segue_a_venda",
            "Não transfere a conversa nem diz que um vendedor vai assumir: responde o brinde e "
            "termina com uma pergunta que leva ao próximo passo da venda.",
        ),
    ),
    checagens=_checagens,
)
