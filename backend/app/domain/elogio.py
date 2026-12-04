"""Elogio da escolha do cliente: frase curta ligada a um atributo real do item (sem IO).

O metodo de vendas da Power pede aprovar a escolha com um elogio verdadeiro. O modelo as vezes so
descreve o aparelho; o codigo monta a frase com o que o item tem de fato, nesta ordem: bateria
alta (seminovo), armazenamento grande, aparelho novo, a cor. `aprova_a_escolha` diz se o texto da
IA ja traz uma aprovacao (nesse caso nada e acrescentado).
"""

from __future__ import annotations

import re
import unicodedata

BATERIA_BOA = 90
CAPACIDADE_GRANDE_GB = 256

_APROVA = re.compile(
    r"\b(boa|otima|excelente|bela|grande|linda) escolha\b|\bescolha certa\b|\bacertou\b|"
    r"\bmandou bem\b|\bcurti\b|\bboa pedida\b"
)
# Elogio a um atributo do aparelho ("a cor e muito elegante", "a camera e excelente").
_ATRIBUTO = r"(?:cor|camera|bateria|tela|armazenamento|memoria|desempenho|design|acabamento|visual)"
_ADJETIVO = (
    r"(?:elegante|linda|lindo|bonita|bonito|excelente|otima|otimo|perfeita|perfeito|incrivel|"
    r"show|top|maravilhosa|maravilhoso|sensacional|espetacular|impecavel)"
)
_APROVA_ATRIBUTO = re.compile(
    rf"\b{_ATRIBUTO}\b(?:\s+\w+){{0,3}}?\s+(?:muito |super |bem |realmente )?{_ADJETIVO}\b"
    r"|\b(?:otima|excelente|bela|linda|boa) (?:opcao|unidade)\b(?! d[eao]\b)"
    r"|\b(?:otimo|excelente|belo|lindo) (?:aparelho|modelo|produto)\b"
)


def _normalizar(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def aprova_a_escolha(texto: str) -> bool:
    """O texto ja aprova a escolha ("boa escolha", "mandou bem", "acertou", "a cor e linda")?"""
    limpo = _normalizar(texto)
    return _APROVA.search(limpo) is not None or _APROVA_ATRIBUTO.search(limpo) is not None


def _atributo(
    capacidade_gb: int | None, condicao: str | None, bateria_pct: int | None, cor: str | None
) -> str | None:
    if condicao == "seminovo" and bateria_pct is not None and bateria_pct >= BATERIA_BOA:
        return f"a bateria em {bateria_pct}% está ótima"
    if capacidade_gb is not None and capacidade_gb >= CAPACIDADE_GRANDE_GB:
        return f"os {capacidade_gb}GB dão espaço de sobra"
    if condicao == "novo":
        return "ele é novo, sem uso nenhum"
    if cor:
        return f"a cor {cor.lower()} é muito bonita"
    return None


def elogio_do_item(
    *,
    capacidade_gb: int | None,
    condicao: str | None,
    bateria_pct: int | None,
    cor: str | None,
    leve: bool = False,
) -> str:
    """ "Ótima escolha: <atributo>." / leve (informal, giria): "Boa escolha! <Atributo>." """
    atributo = _atributo(capacidade_gb, condicao, bateria_pct, cor)
    if leve:
        return "Boa escolha!" + (f" {atributo[:1].upper()}{atributo[1:]}." if atributo else "")
    return f"Ótima escolha: {atributo}." if atributo else "Ótima escolha!"
