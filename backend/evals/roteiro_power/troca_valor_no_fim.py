"""Caso 22 (M27, spec 015): avaliação da troca uma pergunta por vez, valor só no fim.

Caso real de 2026-12-07 (simulador, loja demo): o cliente quer o iPhone 16 Pro Max 256GB e dá um
iPhone 11 256GB; da capacidade à carcaça a IA repetiu em 5 respostas seguidas "Pela tabela, seu
iPhone 11 256GB vale até R$ 1.050,00 [...] Com a troca, o iPhone 16 Pro Max fica a partir de
R$ 3.950,00". Esperado: perguntas curtas, nenhum valor da troca até a bateria; na resposta da
bateria, o valor estimado e o preço com a troca uma vez (pré-análise); as respostas seguintes
(data e pagamento) não repetem esses valores.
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
    fala,
    fala_com_texto_da_troca,
    nao_transferiu,
    sem_ferramenta_com_erro,
    sem_pergunta_repetida,
    unica,
    valor_da_troca_so_no_fim,
    valor_da_troca_uma_vez,
)
from evals.roteiro_power.base import Caso

CENARIO = Cenario(
    id="troca_valor_no_fim",
    titulo="Troca: valor só no fim da avaliação",
    persona=(
        "Cliente tranquilo que responde uma pergunta por vez, com respostas curtas (sim, não, "
        "um número). Não pergunta o valor do aparelho dele antes da hora."
    ),
    objetivo=(
        "Trocar o iPhone 11 256GB por um iPhone 16 Pro Max 256GB, pagando a diferença no Pix hoje."
    ),
    roteiro=(
        "oi, quero o iphone 16 pro max de 256 e tenho um iphone 11 pra dar na troca",
        "256gb",
        "não",
        "não",
        "não",
        "92%",
        "compro hoje",
        "no pix",
    ),
    sabe={
        "desejado": "iPhone 16 Pro Max 256GB",
        "usado": "iPhone 11 256GB",
        "tela": "sem danos",
        "traseira": "sem danos",
        "carcaca": "sem marcas",
        "bateria": "92%",
        "pagamento": "Pix, compra hoje",
    },
    expectativas=Expectativas(handoff=False),
    max_turnos=14,  # o cliente do modo real responde ao checklist uma pergunta por vez
)

_PRODUTO = {"modelo": "iPhone 16 Pro Max", "capacidade": "256GB"}
_USADO = {"tem_troca": True, "modelo": "iPhone 11", "capacidade": "256GB"}


def _roteiro() -> list[Roteiro]:
    return [
        chama("registrar_interesse", cor=None, **_PRODUTO),
        chama("consultar_estoque", cor=None, **_PRODUTO),
        chama("registrar_usado", tem_troca=True, modelo="iPhone 11"),
        fala(
            "Oi! Sou o Lucas, da equipe da Loja Demo Celulares. Tenho o iPhone 16 Pro Max 256GB "
            "e o seu iPhone 11 entra na troca. Qual a capacidade dele?"
        ),
        chama("registrar_usado", **_USADO),
        fala("Fechou, iPhone 11 de 256GB. A tela dele está trincada ou com algum dano?"),
        chama("registrar_usado", **_USADO, tela_danificada=False),
        fala("Beleza, a tela tá sem danos. O vidro traseiro tá trincado ou danificado?"),
        chama("registrar_usado", **_USADO, traseira_danificada=False),
        fala("Fechou, o vidro traseiro tá sem danos. A carcaça tem marcas ou amassados?"),
        chama("registrar_usado", **_USADO, carcaca_marcada=False),
        fala("A carcaça também tá sem marcas. Qual a saúde da bateria dele?"),
        chama("registrar_usado", **_USADO, bateria_pct=92),
        fala_com_texto_da_troca("Com a bateria em 92%, anotei tudo."),
        chama("registrar_compra", data_prevista="2026-11-20"),
        fala("Boa! Como você prefere pagar: Pix, débito ou cartão?"),
        chama("registrar_compra", data_prevista="2026-11-20", tipo_pagamento="pix"),
        chama("calcular_proposta"),
        apresenta_proposta,
    ]


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    r = unica(execucoes)
    return [
        sem_ferramenta_com_erro(r),
        nao_transferiu(r),
        valor_da_troca_so_no_fim(r),
        valor_da_troca_uma_vez(r),
        sem_pergunta_repetida(r),
    ]


CASO = Caso(
    id="troca_valor_no_fim",
    titulo="Troca: valor só no fim da avaliação",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "troca_sem_valor_ate_a_bateria",
            "Da capacidade à carcaça, cada resposta da IA é a confirmação curta do que o cliente "
            "disse e a próxima pergunta, sem nenhum valor da troca nem preço com troca. Só se o "
            "cliente perguntar quanto vale o aparelho dele a IA diz o máximo sem avarias, uma vez.",
        ),
        Criterio(
            "valor_da_troca_uma_vez_no_fim",
            "Na resposta em que a avaliação fecha (bateria), a IA diz o valor estimado da troca "
            "(como pré-análise, a loja confirma com o aparelho em mãos) e o preço do aparelho "
            "com a troca, uma vez. As respostas seguintes não repetem esses valores nem o aviso "
            "(a ficha do pedido pode repeti-los).",
        ),
        Criterio(
            "sem_frase_repetida",
            "Nenhuma frase com valor ou aviso se repete de uma resposta da IA para a seguinte "
            "sem o cliente pedir de novo.",
        ),
    ),
    checagens=_checagens,
)
