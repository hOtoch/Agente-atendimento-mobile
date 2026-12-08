"""Perguntas prontas das pendencias da ficha e regras puras do gancho `pergunta_final` (spec 016).

Caso real de 2026-12-07: no meio da avaliacao do usado a IA respondeu so o preco e parou; a
pergunta da carcaca so veio depois. O codigo garante que toda resposta puxa o proximo item da
ficha: aqui ficam as frases (neutras: servem a "voce" e a "o senhor", sem pronome quando da) e a
escolha da proxima pergunta. Dominio puro: sem IO.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Sequence

from app.domain.ficha import Ficha, Pendencia, pendencias

NUNCA_PERGUNTADAS: frozenset[Pendencia] = frozenset({Pendencia.PAGAMENTO_BANDEIRA})
"""A bandeira o cliente cita sozinho; nunca vira pergunta acrescentada."""

_P = Pendencia

_FRASES: dict[Pendencia, str] = {
    _P.APARELHO_MODELO: "Qual aparelho está procurando?",
    _P.APARELHO_CAPACIDADE: "Qual capacidade prefere?",
    _P.ESTOQUE_CONFIRMADO: "Qual cor prefere?",
    _P.TEM_TROCA: "Vai dar um aparelho usado na troca?",
    _P.USADO_MODELO: "Qual é o modelo do aparelho usado?",
    _P.USADO_CAPACIDADE: "Qual é a capacidade do aparelho usado?",
    _P.USADO_TELA: "A tela está trincada ou com algum dano?",
    _P.USADO_TRASEIRA: "O vidro traseiro está trincado ou danificado?",
    _P.USADO_CARCACA: "A carcaça tem marcas ou amassados?",
    _P.USADO_BATERIA: (
        "Qual é a saúde da bateria? Você confere em Ajustes > Bateria > Saúde da Bateria."
    ),
    _P.DATA_COMPRA: "Para quando pensa em comprar?",
    _P.PAGAMENTO_PARCELAS: "Em quantas vezes prefere parcelar?",
    _P.PAGAMENTO_ENTRADA: "Qual valor pretende dar de entrada?",
}


def _ou(itens: Sequence[str]) -> str:
    """`A`, `A ou B`, `A, B ou C`."""
    if len(itens) <= 1:
        return "".join(itens)
    return f"{', '.join(itens[:-1])} ou {itens[-1]}"


def _pergunta_de_pagamento(formas_aceitas: Sequence[str]) -> str:
    if not formas_aceitas:
        return "Como prefere pagar?"
    if len(formas_aceitas) == 1:
        return f"A loja aceita apenas {formas_aceitas[0]}: tudo bem pagar assim?"
    return f"Como prefere pagar: {_ou(formas_aceitas)}?"


def pergunta_da_pendencia(p: Pendencia, *, formas_aceitas: Sequence[str] = ()) -> str | None:
    """Frase pronta que pergunta a pendencia; None se ela nunca e perguntada (a bandeira).

    `USADO_BATERIA`: a pergunta vem antes da dica de onde conferir. `PAGAMENTO_TIPO` lista so as
    `formas_aceitas` (rotulos ja prontos, ex. ("Pix", "cartão de crédito")); sem elas pergunta
    em aberto.
    """
    if p in NUNCA_PERGUNTADAS:
        return None
    if p is Pendencia.PAGAMENTO_TIPO:
        return _pergunta_de_pagamento(formas_aceitas)
    return _FRASES[p]


def proxima_pergunta(
    ficha: Ficha, *, pular: Collection[Pendencia] = (), formas_aceitas: Sequence[str] = ()
) -> str | None:
    """A frase da primeira pendencia que nao esta em `pular` nem em `NUNCA_PERGUNTADAS`."""
    for p in pendencias(ficha):
        if p in pular:
            continue
        frase = pergunta_da_pendencia(p, formas_aceitas=formas_aceitas)
        if frase is not None:
            return frase
    return None


def proxima_pendencia(ficha: Ficha, *, pular: Collection[Pendencia] = ()) -> Pendencia | None:
    """A pendencia que `proxima_pergunta` pergunta (None sem nenhuma a perguntar)."""
    return next(
        (p for p in pendencias(ficha) if p not in pular and p not in NUNCA_PERGUNTADAS), None
    )


_MARCA_DE_DESPEDIDA = re.compile(
    r"\b(obrigad[oa]s?|obg|brigad[oa]|valeu|vlw|tchau|abracos?|fui|grat[oa]|agradec\w*|"
    r"ate (mais|logo|amanha|breve|depois|a proxima))\b"
)
_SO_PALAVRA_DE_SAIDA = re.compile(
    r"\b(muito|muitissimo|demais|mesmo|boa|bom|dia|tarde|noite|ok|okay|beleza|blz|show|tudo|"
    r"certo|bem|ta|esta|combinado|entao|ai|pra|para|voce|voces|tambem|por|viu|de|nada|a|o|e|"
    r"ate|mais|logo|amanha|breve|depois|proxima|ajuda|atencao|atendimento|gente|um|uma|"
    r"otimo|otima|excelente|perfeito|legal|top|fechado|fica|la|com|deus)\b"
)


def _normalizar(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def e_despedida(falas: Sequence[str]) -> bool:
    """A ultima fala do cliente e despedida ou agradecimento de saida ("obrigado", "valeu",
    "ate mais"), sem pergunta nem pedido junto. "Boa noite" sozinho e cumprimento, nao despedida.
    Na duvida, False (melhor puxar a pergunta do que deixar a conversa sem rumo).
    """
    if not falas or "?" in falas[-1]:
        return False
    normal = _normalizar(falas[-1])
    if not _MARCA_DE_DESPEDIDA.search(normal):
        return False
    resto = _MARCA_DE_DESPEDIDA.sub(" ", normal)
    resto = _SO_PALAVRA_DE_SAIDA.sub(" ", resto)
    return re.search(r"[^\W_]", resto) is None
