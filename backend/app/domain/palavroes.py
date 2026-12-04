"""Palavroes e ofensas comuns do portugues do Brasil, para o perfil de atendimento.

A lista e fixa e esta ja normalizada (minusculas, sem acento). O casamento e por palavra
inteira: "cuscuz" e "custo" passam, "cu" sozinho nao. Dominio puro, sem IO.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

PALAVROES: Final[frozenset[str]] = frozenset(
    {
        # baixo calao
        "caralho",
        "caralhos",
        "carai",
        "caraio",
        "porra",
        "porras",
        "merda",
        "merdas",
        "bosta",
        "bostas",
        "cacete",
        "puta",
        "putas",
        "puto",
        "putos",
        "putaria",
        "foda",
        "fodas",
        "foder",
        "fodeu",
        "fodido",
        "fodida",
        "fodase",
        "cu",
        "cus",
        "cuzao",
        "cuzoes",
        "buceta",
        "bucetas",
        "xoxota",
        "xereca",
        "piroca",
        "punheta",
        "punheteiro",
        "viado",
        "viados",
        "viadinho",
        "bicha",
        "corno",
        "cornos",
        # ofensas
        "arrombado",
        "arrombada",
        "babaca",
        "babacas",
        "otario",
        "otaria",
        "idiota",
        "idiotas",
        "imbecil",
        "imbecis",
        "retardado",
        "retardada",
        "cretino",
        "cretina",
        "desgraca",
        "desgracado",
        "desgracada",
        "vagabundo",
        "vagabunda",
        "piranha",
        "safado",
        "safada",
        "escroto",
        "escrota",
        "lazarento",
        # siglas e abreviacoes
        "pqp",
        "fdp",
        "vsf",
        "vtnc",
        "tnc",
        "krl",
        "bct",
    }
)

_PALAVRA = re.compile(r"[a-z0-9]+")


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in sem_acento if not unicodedata.combining(c)).casefold()


def tem_palavrao(texto: str) -> bool:
    """True se alguma palavra inteira do texto esta na lista (sem acento, sem caixa)."""
    return any(p in PALAVROES for p in _PALAVRA.findall(_normalizar(texto)))
