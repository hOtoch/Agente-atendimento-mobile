"""Abertura da resposta: o cumprimento e a apresentacao do comeco do texto (dominio puro).

`separar_abertura` devolve `(abertura, resto)`. A abertura sao as frases do comeco que sao
cumprimento ("Boa tarde.", ate 8 palavras, sem "?"; ou a pergunta curta de cumprimento, "Oi, tudo
certo?", `e_pergunta_de_cumprimento`) ou apresentacao ("Sou Lucas, ... da Loja X.":
"sou", "aqui e", "me chamo", "meu nome" ou o nome da loja/do atendente). O codigo que acrescenta
uma frase (elogio da escolha, preco pedido) a poe DEPOIS da abertura, nunca na frente dela.

As regras de cumprimento e apresentacao espelham as do gancho `turno/apresentacao.py`
(`_SAUDACAO`, `_APRESENTACAO`); as duas copias ficam registradas como divida ate o gancho passar
a usar esta funcao.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

_SAUDACAO = re.compile(
    r"^\W*(?:oi+|ol[áa]|opa|e\s+a[íi]|fala|bom\s+dia|boa\s+tarde|boa\s+noite|hey|hello)\b",
    re.IGNORECASE,
)
_APRESENTACAO = re.compile(
    r"\bsou\b|\baqui\s+[ée]\b|\bme\s+chamo\b|\bmeu\s+nome\b",
    re.IGNORECASE,
)
_FIM_DE_FRASE = re.compile(r"(?<=[.!?])\s+")
_PERGUNTA_DE_CUMPRIMENTO = re.compile(
    r"(?:^|\W)(?:tudo\s+bem|tudo\s+bom|tudo\s+certo|como\s+vai|beleza)"
    r"(?:\s+(?:com\s+)?(?:voc[eê]|vc|o\s+senhor|a\s+senhora))?\s*\?+\W*$",
    re.IGNORECASE,
)
_MAX_PALAVRAS_PERGUNTA_DE_CUMPRIMENTO = 6
_MAX_PALAVRAS_SAUDACAO = 8
_MAX_PALAVRAS_APRESENTACAO = 15
"""Frase mais longa que isso e conteudo, mesmo se citar a loja ou o atendente."""


def e_pergunta_de_cumprimento(frase: str) -> bool:
    """ "Tudo bem?", "Oi, tudo certo?": cumprimento curto, nao e pergunta de qualificacao."""
    return (
        len(frase.split()) <= _MAX_PALAVRAS_PERGUNTA_DE_CUMPRIMENTO
        and _PERGUNTA_DE_CUMPRIMENTO.search(frase) is not None
    )


def _e_cumprimento(frase: str) -> bool:
    if e_pergunta_de_cumprimento(frase):
        return True
    return (
        _SAUDACAO.match(frase) is not None
        and "?" not in frase
        and len(frase.split()) <= _MAX_PALAVRAS_SAUDACAO
    )


def _e_apresentacao(frase: str, nomes: tuple[str, ...]) -> bool:
    if "?" in frase or "R$" in frase or len(frase.split()) > _MAX_PALAVRAS_APRESENTACAO:
        return False
    if _APRESENTACAO.search(frase):
        return True
    minusculo = frase.lower()
    return any(n in minusculo for n in nomes)


def separar_abertura(texto: str, nomes: Iterable[str] = ()) -> tuple[str, str]:
    """`(abertura, resto)`; sem abertura, `("", texto)`. `nomes`: loja e atendente."""
    procurados = tuple(n.strip().lower() for n in nomes if n and n.strip())
    corpo = texto.lstrip()
    fim = 0  # posicao, em `corpo`, onde a abertura termina
    inicio = 0
    while inicio < len(corpo):
        corte = _FIM_DE_FRASE.search(corpo, inicio)
        termino = corte.start() if corte else len(corpo)
        frase = corpo[inicio:termino]
        if not (_e_cumprimento(frase) or _e_apresentacao(frase, procurados)):
            break
        fim = termino
        inicio = corte.end() if corte else len(corpo)
    if fim == 0:
        return "", texto
    return corpo[:fim].rstrip(), corpo[fim:].lstrip()
