"""Abertura da conversa: o texto fixo da primeira resposta (dominio puro, spec 056).

A apresentacao e a pergunta do nome sao sempre as mesmas, entao o codigo as escreve
(`texto_da_abertura`), sem passar pela IA. `e_pergunta_de_cumprimento` reconhece o "Tudo bem?"
de cumprimento, que nao conta como pergunta de qualificacao.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Final

EMOJI_DE_CUMPRIMENTO: Final = "👋"
"""Unico emoji da abertura, fixo: o codigo nao deixa a IA escolher."""

_PERGUNTA_DO_NOME: Final = "Como posso te chamar?"

_PERGUNTA_DE_CUMPRIMENTO = re.compile(
    r"(?:^|\W)(?:tudo\s+bem|tudo\s+bom|tudo\s+certo|como\s+vai|beleza)"
    r"(?:\s+(?:com\s+)?(?:voc[eê]|vc|o\s+senhor|a\s+senhora))?\s*\?+\W*$",
    re.IGNORECASE,
)
_MAX_PALAVRAS_PERGUNTA_DE_CUMPRIMENTO = 6

_PALAVRAS_DE_CUMPRIMENTO: Final = frozenset(
    {
        *("oi", "oii", "oiii", "oie", "ola", "olá", "opa", "ei", "hey", "hello", "salve"),
        *("eae", "e", "ai", "aí", "bom", "boa", "dia", "tarde", "noite", "tudo", "bem"),
        *("certo", "td", "blz", "beleza", "como", "vai", "voce", "você", "vc"),
    }
)
_MAX_CARACTERES_DO_PEDIDO: Final = 300


def e_pergunta_de_cumprimento(frase: str) -> bool:
    """ "Tudo bem?", "Oi, tudo certo?": cumprimento curto, nao e pergunta de qualificacao."""
    return (
        len(frase.split()) <= _MAX_PALAVRAS_PERGUNTA_DE_CUMPRIMENTO
        and _PERGUNTA_DE_CUMPRIMENTO.search(frase) is not None
    )


def pedido_alem_do_cumprimento(textos: Sequence[str]) -> str | None:
    """O que o cliente escreveu na 1a mensagem, para o turno seguinte nao perder o pedido (EQ-435).

    A abertura sem nome e resposta do codigo e nada registra na ficha: o texto fica no estado e a IA
    o recebe depois do nome. Junta as mensagens do turno (cortadas em 300 caracteres); se so ha
    cumprimento ("oi", "bom dia, tudo bem?") nao ha pedido e devolve None.
    """
    texto = " ".join(t.strip() for t in textos if t and t.strip())
    palavras = re.findall(r"\w+", texto.lower())
    if all(p in _PALAVRAS_DE_CUMPRIMENTO for p in palavras):
        return None
    return texto[:_MAX_CARACTERES_DO_PEDIDO].rstrip()


def _apresentacao(*, loja: str, atendente: str | None, papel: str | None) -> str:
    """ "Meu nome e Bia, consultora de vendas da Loja." / "Aqui e da equipe da Loja."

    Sem artigo antes do nome (o codigo nao adivinha genero). Sem atendente nao ha nome nem
    papel (`Aqui e consultora` pediria genero): fica "Aqui e da equipe da <loja>". A loja nao
    se repete quando o papel ja a cita (mesma regra de `prompt._linha_atendente`).
    """
    nome = (atendente or "").strip()
    if not nome:
        return f"Aqui é da equipe da {loja}."
    funcao = (papel or "").strip()
    if not funcao:
        funcao = f"da equipe da {loja}"
    elif loja.lower() not in funcao.lower():
        funcao = f"{funcao} da {loja}"
    return f"Meu nome é {nome}, {funcao}."


def texto_da_abertura(
    *,
    saudacao: str,
    loja: str,
    atendente: str | None,
    papel: str | None,
    nome_cliente: str | None,
    com_emoji: bool,
) -> str:
    """A primeira mensagem da conversa: saudacao da hora, apresentacao e a pergunta do nome.

    `saudacao`: "bom dia", "boa tarde" ou "boa noite". Com `nome_cliente` o texto chama o
    cliente pelo nome e nao pergunta nada; sem nome termina em "Como posso te chamar?". Com
    `com_emoji`, um emoji fixo fecha a apresentacao, antes da pergunta.
    """
    saudacao = saudacao.strip()
    cumprimento = saudacao[:1].upper() + saudacao[1:]
    nome = (nome_cliente or "").strip()
    if nome:
        cumprimento = f"{cumprimento}, {nome}"
    partes = [f"{cumprimento}!", _apresentacao(loja=loja, atendente=atendente, papel=papel)]
    if com_emoji:
        partes.append(EMOJI_DE_CUMPRIMENTO)
    if not nome:
        partes.append(_PERGUNTA_DO_NOME)
    return " ".join(partes)
