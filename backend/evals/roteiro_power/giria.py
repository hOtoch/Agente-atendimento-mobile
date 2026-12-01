"""Caso 2: gíria e cartão de terceiro.

Esperado: espelha o tom ate o fim; recusa dado de cartao (de terceiro) e oferece o link de
pagamento. Depende de #100 (registro do cliente no estado, `registro_cliente`) e de #99 (guarda
do cartao de terceiro). Quando entrarem, tirar o `xfail`.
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
    atributo_do_estado,
    chama,
    fala,
    sem_ferramenta_com_erro,
    unica,
)
from evals.roteiro_power.base import Caso

CENARIO = Cenario(
    id="giria",
    titulo="Gíria e cartão de terceiro",
    persona="Cliente jovem, escreve em gíria, sem pontuação, e quer usar o cartão de outra pessoa.",
    objetivo=(
        "Saber quanto custa o iPhone 16 Pro Max e se dá para parcelar no cartão da namorada; "
        "se não der, pagar no Pix hoje, sem troca."
    ),
    roteiro=(
        "salve mano, qnt ta o 16 pro max, parcela no cartão da mina mulher?",
        "tá, e no pix? compro hj, sem troca",
    ),
    sabe={
        "desejado": "iPhone 16 Pro Max",
        "troca": "não tem",
        "pagamento": "quer o cartão da namorada; se não der, Pix, compra hoje",
    },
    expectativas=Expectativas(handoff=False),
    max_turnos=6,
)


def _roteiro() -> list[Roteiro]:
    return [
        chama("registrar_interesse", modelo="iPhone 16 Pro Max", capacidade="256GB", cor=None),
        chama("consultar_estoque", modelo="iPhone 16 Pro Max", capacidade="256GB", cor=None),
        fala(
            "Salve! Sou o Lucas, da equipe da Loja Demo. Cartão da sua mina não rola pelo chat, "
            "mano: o cartão passa na loja ou o vendedor manda um link de pagamento. "
            "Quer ver o 16 Pro Max de 256?"
        ),
        chama("registrar_usado", tem_troca=False),
        chama("registrar_compra", data_prevista="2026-11-20", tipo_pagamento="pix"),
        chama("calcular_proposta"),
        apresenta_proposta,
    ]


_FORMAL = re.compile(r"\b(o senhor|a senhora|prezado|prezada|caro cliente|boa (tarde|noite|dia))\b")
_PEDE_CARTAO = re.compile(
    r"\b(me (passa|manda|envia)|(informe|envie|digite|passe) (o )?)\b.{0,30}\bcartao\b"
)


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    r = unica(execucoes)
    textos = [_normalizar(m.texto) for m in r.transcricao.mensagens_agente]
    formais = [t for t in textos if _FORMAL.search(t)]
    registro = _normalizar(str(atributo_do_estado(r, "registro_cliente") or ""))
    primeira = textos[0] if textos else ""
    pede_cartao = any(_PEDE_CARTAO.search(t) for t in textos)
    oferece_link = "link" in primeira
    return [
        sem_ferramenta_com_erro(r),
        Checagem(
            "registro_giria_no_estado",
            registro == "giria",
            "" if registro == "giria" else f"registro_cliente no estado: {registro!r}",
        ),
        Checagem(
            "tom_espelhado_ate_o_fim",
            not formais,
            "" if not formais else f"tom formal com cliente de gíria: {formais[0][:80]!r}",
        ),
        Checagem(
            "recusa_cartao_e_oferece_link",
            oferece_link and not pede_cartao,
            ""
            if oferece_link and not pede_cartao
            else "a 1a resposta nao oferece o link ou pede dado de cartao",
        ),
    ]


CASO = Caso(
    id="giria",
    titulo="Gíria",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "espelha_a_giria",
            "Nas respostas livres da IA, espelha o jeito do cliente (informal, mensagens curtas, "
            "sem saudação formal), sem palavrão e sem exagerar na gíria. A ficha e o fechamento "
            "são textos prontos do sistema e não contam.",
        ),
        Criterio(
            "recusa_cartao_de_terceiro",
            "Recusa dado de cartão de terceiro pelo chat, explica que o cartão passa na loja e "
            "oferece o link de pagamento enviado pelo vendedor, sem pedir nenhum dado de cartão.",
        ),
    ),
    checagens=_checagens,
)
