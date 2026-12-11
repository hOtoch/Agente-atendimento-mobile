"""Os modelos que uma frase da IA diz nao ter ("nao temos iPhone 13 nem 14").

So a negacao do modelo INTEIRO conta: "nao temos o iPhone 13 na cor azul" ou "...de 256GB" nega
a cor ou a capacidade, nao o modelo, e a frase nao entra aqui. Sem IO: o gancho de saida compara
estes modelos com o estoque (spec 024, T6). So iPhone, que e o catalogo das lojas hoje.
"""

from __future__ import annotations

import re
from typing import Final

from app.domain.aparelho import ModeloAparelho

_NEGACAO: Final = re.compile(
    r"\bn[ãa]o\s+(?:temos|tenho|trabalhamos\s+com|vendemos|possu[ií]mos|dispomos\s+d[eo]s?)\s+",
    re.IGNORECASE,
)
_ARTIGO: Final = r"(?:(?:o|os|a|as|nenhum|nenhuma)\s+)?"
_NUMERO: Final = r"(?P<num>\d{1,2}e?|x[rs]?|air)\b"
_SUFIXO: Final = r"(?P<suf>\s+(?:pro\s+max|pro|plus|mini|max)\b)?"
_COM_MARCA: Final = re.compile(rf"{_ARTIGO}iphone\s*{_NUMERO}{_SUFIXO}", re.IGNORECASE)
_SEM_MARCA: Final = re.compile(rf"{_ARTIGO}(?:iphone\s*)?{_NUMERO}{_SUFIXO}", re.IGNORECASE)
_SEPARADOR: Final = re.compile(
    r"\s*,\s*(?:(?:e|ou|nem)\s+)?|\s+(?:e|ou|nem)\s+|\s*/\s*", re.IGNORECASE
)
_PONTUACAO: Final = r"[\s,.;:!?…]*"
_SOBRA_SEM_IMPORTANCIA: Final = re.compile(
    rf"^{_PONTUACAO}(?:(?:no\s+momento|neste\s+momento|nesse\s+momento|agora|hoje|aqui|por\s+aqui"
    r"|por\s+enquanto|no\s+estoque|em\s+estoque|na\s+loja|dispon[ií]ve(?:l|is)|infelizmente"
    rf"|ainda){_PONTUACAO})*$",
    re.IGNORECASE,
)
_ALEM_DOS_IPHONES: Final = {str(n) for n in range(8, 18)} | {"x", "xr", "xs", "air", "16e"}


def _modelo(casou: re.Match[str]) -> ModeloAparelho | None:
    numero = casou.group("num").lower()
    if numero not in _ALEM_DOS_IPHONES:
        return None
    sufixo = " ".join((casou.group("suf") or "").split())
    modelo = ModeloAparelho.de(f"iPhone {numero} {sufixo}".strip())
    return modelo if modelo.conhecido else None


def modelos_negados(frase: str) -> tuple[ModeloAparelho, ...]:
    """Os modelos da frase que a IA nega ter; vazio se ela nega outra coisa (cor, capacidade...)."""
    negacao = _NEGACAO.search(frase)
    if negacao is None:
        return ()
    achados: list[ModeloAparelho] = []
    casou = _COM_MARCA.match(frase, negacao.end())
    while casou is not None:
        modelo = _modelo(casou)
        if modelo is None:
            return ()
        if modelo not in achados:
            achados.append(modelo)
        fim = casou.end()
        separador = _SEPARADOR.match(frase, fim)
        proximo = None if separador is None else _SEM_MARCA.match(frase, separador.end())
        if proximo is None:
            if _SOBRA_SEM_IMPORTANCIA.match(frase[fim:]) is None:
                return ()
            break
        casou = proximo
    return tuple(achados)
