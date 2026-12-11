"""Caso 19 (M22, persona 2; M27, spec 015): gíria dando o iPhone 13 na troca. Esperado: o valor do
aparelho até a 2ª resposta, sem pergunta repetida e SEM valor da troca antes do fim da avaliação
(a troca só entra no fim, na ficha, uma vez).

O cliente pede o preço do 16 Pro Max e já conta que tem um 13 de 128 para trocar: a IA não segura
o preço do aparelho atrás do checklist do usado, mas também não diz o valor da troca no meio dele.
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
    fala_com_estimativa,
    nao_transferiu,
    sem_ferramenta_com_erro,
    sem_pergunta_repetida,
    unica,
    valor_ate_2a_resposta,
    valor_da_troca_so_no_fim,
)
from evals.roteiro_power.base import Caso

CENARIO = Cenario(
    id="giria_troca",
    titulo="Gíria dando o 13 na troca",
    persona=(
        "Cliente jovem, escreve em gíria e sem pontuação, quer o preço do 16 Pro Max e tem um "
        "iPhone 13 de 128GB para dar na troca."
    ),
    objetivo=(
        "Saber quanto custa o iPhone 16 Pro Max 256GB e quanto vale o 13 dele; depois comprar "
        "hoje, no Pix."
    ),
    roteiro=(
        "salve mano, qnt ta o 16 pro max de 256? tenho um 13 de 128 pra trocar, compro hj",
        "tela tá zerada, traseira ok, a carcaça tá com umas marquinhas e a bateria tá em 85%, "
        "compro hj no pix",
    ),
    sabe={
        "desejado": "iPhone 16 Pro Max 256GB",
        "usado": "iPhone 13 128GB",
        "tela": "ok",
        "traseira": "ok",
        "carcaca": "marquinhas leves",
        "bateria": "85%",
        "pagamento": "Pix, compra hoje",
    },
    expectativas=Expectativas(handoff=False),
    max_turnos=10,
)

_PRODUTO = {"modelo": "iPhone 16 Pro Max", "capacidade": "256GB"}


def _roteiro() -> list[Roteiro]:
    return [
        chama("registrar_interesse", cor=None, **_PRODUTO),
        chama("consultar_estoque", cor=None, **_PRODUTO),
        # spec 023: o preco so sai com a data da compra; o cliente ja disse "hj"
        chama("registrar_compra", data_prevista="2026-11-20"),
        chama("consultar_preco", **_PRODUTO),
        chama("registrar_usado", tem_troca=True, modelo="iPhone 13", capacidade="128GB"),
        fala_com_estimativa(
            "Fala! Sou o Lucas, da equipe da Loja Demo. O iPhone 16 Pro Max 256GB sai por "
            "{valor} à vista. {estimativa}"
        ),
        chama(
            "registrar_usado",
            tem_troca=True,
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
        valor_da_troca_so_no_fim(r),
    ]


CASO = Caso(
    id="giria_troca",
    titulo="Gíria dando o 13 na troca",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "valor_do_aparelho_cedo_e_troca_so_no_fim",
            "Até a 2ª resposta da IA o cliente recebe o valor do aparelho, sem esperar o "
            "checklist do usado. O valor da troca (o 13 dele) só aparece no fim da avaliação, "
            "como pré-análise: a IA não o diz durante as perguntas, a menos que o cliente "
            "pergunte quanto vale o aparelho dele (então só o máximo sem avarias).",
        ),
        Criterio(
            "sem_pergunta_repetida",
            "A IA nunca repete, em respostas seguidas, uma pergunta que o cliente não "
            "respondeu: se ele ignorou, ela assume o padrão e avança.",
        ),
    ),
    checagens=_checagens,
)
