"""Falas de negociacao do cliente (spec 024): ameaca de ir embora e citacao de concorrente.

Puro, sem IO. O CODIGO le a fala e decide se o gancho do turno age; a IA so conversa.
Comparacao sem acento e sem diferenca de caixa.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

_NEGADORES: Final = frozenset({"nao", "nem", "nunca", "jamais"})
_JANELA_DA_NEGACAO: Final = 3
_FIM_DE_FRASE: Final = re.compile(r"[,.;!?]")

_OUTRO_LUGAR: Final = r"(?:outr[oa]s?|concorrenc\w*|concorrente\w*)"
_AMEACAS_SEMPRE: Final = tuple(
    re.compile(padrao)
    for padrao in (
        rf"\bvou (?:comprar|procurar|fechar|buscar) (?:em|na|no|com|de) {_OUTRO_LUGAR}\b",
        r"\bvou (?:desistir|cancelar)\b",
        r"\bdeixa pra la\b",
    )
)
_VOU_EMBORA: Final = re.compile(r"\bvou embora\b")
_CONTEXTO_DE_COMPRA: Final = re.compile(
    r"\b(?:desconto\w*|caro|cara|salgad[oa]|preco|valor|parcela\w*|baixa\w*|abaixa\w*|"
    r"melhor|compra\w*|senao|proposta|oferta|condicao|barato)\b|\bse nao\b"
)

_CITA_CONCORRENTE: Final = tuple(
    re.compile(padrao)
    for padrao in (
        r"\boutr[ao]s? (?:loja|lojas|revenda|revendas|lugar|lugares)\b",
        r"\bconcorrent\w*|\bconcorrenc\w*",
        r"\b(?:no|num|nesse|naquele) (?:outro )?site\b",
        r"\bmercado livre\b|\bmagalu\b|\bmagazine\b|\bamazon\b|\bshopee\b|\bamericanas\b",
        r"\bfast ?shop\b|\bcasas bahia\b|\bkabum\b|\bponto frio\b",
        r"\bmais barato (?:no|na|em|la)\b",
        r"\bla (?:na|no) (?!minha|meu|casa|roca|escola|faculdade|trabalho|firma|empresa)\w+",
    )
)


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", sem_acento).strip()


def _negada(texto: str, inicio: int) -> bool:
    """Negador ate 3 palavras antes de `inicio`, dentro da mesma oracao."""
    oracao = _FIM_DE_FRASE.split(texto[:inicio])[-1]
    return any(p in _NEGADORES for p in oracao.split()[-_JANELA_DA_NEGACAO:])


def ameaca_ir_embora(texto: str) -> bool:
    """O cliente ameaca ir comprar em outro lugar se nao baixar o preco.

    "vou embora" so conta com contexto de compra/preco/desconto na fala ("vou embora as 18h"
    e so um aviso). Negado ("nao vou comprar em outro lugar") nao conta.
    """
    t = _normalizar(texto)
    for padrao in _AMEACAS_SEMPRE:
        achou = padrao.search(t)
        if achou and not _negada(t, achou.start()):
            return True
    achou = _VOU_EMBORA.search(t)
    return bool(achou and not _negada(t, achou.start()) and _CONTEXTO_DE_COMPRA.search(t))


def cita_concorrente(texto: str) -> bool:
    """O cliente cita outra loja, o concorrente ou um site (com ou sem valor)."""
    t = _normalizar(texto)
    return any(padrao.search(t) for padrao in _CITA_CONCORRENTE)
