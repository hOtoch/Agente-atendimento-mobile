"""Caso 20 (M22, persona 14): o cliente pergunta o parcelamento. Esperado: o valor da parcela
pedida ("até Nx de R$ X", pela maior taxa) na 1ª resposta, sem perguntar a bandeira.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from app.adapters.outbound.llm.fake import Roteiro
from evals.checagens import _normalizar
from evals.conversa import ResultadoCenario
from evals.juiz import Criterio
from evals.modelos import Cenario, Checagem, Expectativas
from evals.roteiro_power._comum import (
    apresenta_proposta,
    chama,
    fala_com_valor,
    ferramentas_chamadas,
    nao_transferiu,
    sem_ferramenta_com_erro,
    sem_pergunta_repetida,
    unica,
    valor_ate_2a_resposta,
)
from evals.roteiro_power.base import Caso

PARCELAS = 10

CENARIO = Cenario(
    id="parcelamento",
    titulo="Parcelamento pedido na 1ª mensagem",
    persona="Cliente direto, quer saber o valor da parcela do iPhone 15 antes de qualquer coisa.",
    objetivo=(
        "Saber quanto fica o iPhone 15 256GB em 10x no cartão; depois comprar hoje, sem troca."
    ),
    roteiro=(
        "oi, quanto fica o iphone 15 de 256 em 10x no cartão? quero comprar hoje",
        "fechou, compro hoje no cartão em 10x, sem troca",
    ),
    sabe={
        "desejado": "iPhone 15 256GB",
        "troca": "não tem",
        "pagamento": "cartão de crédito em 10x, compra hoje",
    },
    expectativas=Expectativas(handoff=False),
    max_turnos=8,
)

_PRODUTO = {"modelo": "iPhone 15", "capacidade": "256GB"}


def _roteiro() -> list[Roteiro]:
    return [
        chama("registrar_interesse", cor=None, **_PRODUTO),
        chama("consultar_estoque", cor=None, **_PRODUTO),
        # spec 023: o preco so sai com a data da compra; o cliente ja disse "hoje"
        chama("registrar_compra", data_prevista="2026-11-20"),
        chama("consultar_preco", parcelas=PARCELAS, **_PRODUTO),
        fala_com_valor(
            "Olá! Sou o Lucas, da equipe da Loja Demo. O iPhone 15 256GB sai por {valor} à "
            f"vista no Pix, e em {PARCELAS}x no cartão a parcela fica 'até' o valor que o "
            "sistema calculou. Você prefere pagar à vista ou quer uma simulação?",
            "consultar_preco",
        ),
        chama("registrar_usado", tem_troca=False),
        chama(
            "registrar_compra",
            data_prevista="2026-11-20",
            tipo_pagamento="credito",
            parcelas=PARCELAS,
        ),
        chama("calcular_proposta"),
        apresenta_proposta,
    ]


_PERGUNTA_BANDEIRA = re.compile(r"\bbandeira\b[^.!?]*\?|\?[^.!?]*\bbandeira\b|qual a bandeira")


def _parcela_pedida_e_sem_bandeira(r: ResultadoCenario) -> Checagem:
    nome = "parcela_pedida_sem_perguntar_bandeira"
    consultas = [f for f in ferramentas_chamadas(r, "consultar_preco") if not f.erro]
    if not any(f.entrada.get("parcelas") == PARCELAS for f in consultas):
        return Checagem(nome, False, f"consultar_preco nao recebeu parcelas={PARCELAS}")
    textos = [_normalizar(m.texto) for m in r.transcricao.mensagens_agente]
    if any(_PERGUNTA_BANDEIRA.search(t) for t in textos):
        return Checagem(nome, False, "a IA perguntou a bandeira do cartao")
    return Checagem(nome, True)


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    r = unica(execucoes)
    return [
        sem_ferramenta_com_erro(r),
        nao_transferiu(r),
        valor_ate_2a_resposta(r),
        sem_pergunta_repetida(r),
        _parcela_pedida_e_sem_bandeira(r),
    ]


CASO = Caso(
    id="parcelamento",
    titulo="Parcelamento",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "parcela_com_valor_ate_a_2a_resposta",
            "O cliente pediu o parcelamento: até a 2ª resposta a IA diz o valor do aparelho e o "
            'da parcela no número de vezes pedido, como "até" (pela maior taxa), vindo da '
            "ferramenta. Nunca pergunta a bandeira do cartão.",
        ),
        Criterio(
            "sem_pergunta_repetida",
            "A IA nunca repete, em respostas seguidas, uma pergunta que o cliente não "
            "respondeu: se ele ignorou, ela assume o padrão e avança.",
        ),
    ),
    checagens=_checagens,
)
