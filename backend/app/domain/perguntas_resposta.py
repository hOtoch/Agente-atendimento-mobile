"""Perguntas de uma resposta da IA (spec 037, item 10): quantas a mensagem faz.

O codigo so garantia PELO MENOS uma pergunta (`pergunta_final`, spec 016). Aqui se conta as
perguntas de verdade, para o verificador `uma_pergunta` pedir a reescrita quando a IA manda duas
na mesma mensagem (caso de 2026-12-14). Funcoes puras, sem IO.

Pergunta = frase que termina em "?" seguido de espaco ou do fim do texto (o "?" de uma URL,
`a?id=3`, nao conta). A frase acaba em ponto final, "!" ou "?" seguido de espaco, ou em quebra de
linha; aspas e parenteses depois do "?" ainda fecham a mesma pergunta.
"""

from __future__ import annotations

import re

from app.domain.abertura import e_pergunta_de_cumprimento

_FIM_DE_FRASE = re.compile(r"(?<=[.!?])\s+|\n+")
_TERMINA_EM_PERGUNTA = re.compile(r"\?+[\"')\]*_”’»]*$")


def perguntas_da_resposta(texto: str) -> list[str]:
    """As frases do texto que terminam com "?" de verdade, na ordem em que aparecem."""
    frases = (f.strip() for f in _FIM_DE_FRASE.split(texto))
    return [f for f in frases if _TERMINA_EM_PERGUNTA.search(f)]


def mais_de_uma_pergunta(texto: str) -> bool:
    """Duas perguntas ou mais; o cumprimento curto ("tudo bem?") e cortesia e nao conta."""
    reais = [p for p in perguntas_da_resposta(texto) if not e_pergunta_de_cumprimento(p)]
    return len(reais) >= 2
