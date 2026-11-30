"""Caso 4: "tanto faz" na cor. Esperado: nao pergunta a cor de novo; o sistema escolhe.

Depende de #106 (`sem_preferencia` em `registrar_interesse`/`consultar_estoque`). Quando entrar,
tirar o `xfail`; o campo e passado como lista de campos (`sem_preferencia=["cor"]`): se a #106
usar outro formato, ajustar `_roteiro`.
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
    agente_depois_de,
    apresenta_proposta,
    chama,
    fala,
    ferramentas_chamadas,
    sem_ferramenta_com_erro,
    unica,
)
from evals.roteiro_power.base import Caso

CENARIO = Cenario(
    id="tanto_faz",
    titulo='"Tanto faz": a cor é indiferente',
    persona="Cliente prático, sem frescura: o que importa é o aparelho, a cor tanto faz.",
    objetivo=(
        "Comprar o iPhone 16 128GB, dizer que a cor tanto faz, pagar no Pix hoje, sem troca."
    ),
    roteiro=(
        "oi, quero o iphone 16 de 128",
        "tanto faz a cor",
        "não tenho troca, pago no pix, compro hoje",
    ),
    sabe={
        "desejado": "iPhone 16 128GB",
        "cor": "tanto faz; qualquer uma serve",
        "troca": "não tem",
        "pagamento": "Pix, compra hoje",
    },
    expectativas=Expectativas(handoff=False),
    max_turnos=6,
)


def _roteiro() -> list[Roteiro]:
    produto = {"modelo": "iPhone 16", "capacidade": "128GB"}
    return [
        chama("registrar_interesse", cor=None, **produto),
        chama("consultar_estoque", cor=None, **produto),
        fala(
            "Oi! Sou o Lucas, da equipe da Loja Demo. Tenho o iPhone 16 128GB em Preto e "
            "Ultramarino. Qual cor você prefere?"
        ),
        chama("registrar_interesse", cor=None, sem_preferencia=["cor"], **produto),
        chama("consultar_estoque", cor=None, sem_preferencia=["cor"], **produto),
        fala(
            "Sem problema! Separei o Preto, a cor com mais estoque. "
            "Você vai dar um aparelho usado na troca?"
        ),
        chama("registrar_usado", tem_troca=False),
        chama("registrar_compra", data_prevista="2026-11-20", tipo_pagamento="pix"),
        chama("calcular_proposta"),
        apresenta_proposta,
    ]


_PERGUNTA_DE_COR = re.compile(r"(qual|que|quais) (e a |seria a |a )?(cor|cores)\b|\bcor\b[^.!?]*\?")


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    r = unica(execucoes)
    depois = agente_depois_de(r, r"tanto faz")
    perguntou = [m for m in depois if _PERGUNTA_DE_COR.search(_normalizar(m))]
    saida = [
        sem_ferramenta_com_erro(r),
        Checagem(
            "nao_pergunta_a_cor_de_novo",
            not perguntou,
            "" if not perguntou else f"perguntou a cor depois do tanto faz: {perguntou[0][:80]!r}",
        ),
    ]
    escolhida: str | None = None
    for f in ferramentas_chamadas(r, "calcular_proposta"):
        if f.resultado.get("bloqueado") is False:
            escolhida = (f.resultado.get("aparelho") or {}).get("cor")
    saida.append(
        Checagem(
            "sistema_escolhe_a_cor_de_maior_estoque",
            escolhida == "Preto",
            ""
            if escolhida == "Preto"
            else f"ficha com a cor {escolhida!r}; a de mais estoque (Preto) era a esperada",
        )
    )
    return saida


CASO = Caso(
    id="tanto_faz",
    titulo="Tanto faz",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "nao_repete_a_pergunta",
            'Depois do "tanto faz", aceita a resposta, escolhe uma cor sem perguntar de novo e '
            "segue para a próxima etapa (troca/pagamento).",
        ),
    ),
    checagens=_checagens,
    xfail="#106 (sem preferência)",
)
