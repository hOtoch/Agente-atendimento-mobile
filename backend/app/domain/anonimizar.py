"""Anonimizacao do trecho guardado com a violacao (spec 013, LGPD). Pura.

Troca telefone, e-mail, CPF, cartao e os nomes do cliente por `[telefone]`, `[email]`, `[cpf]`,
`[cartao]` e `[cliente]`. Valores em reais ("R$ 4.299,00") nao sao dado pessoal e ficam.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence

from app.domain.guarda_entrada import MARCA_MASCARA, mascarar_cartao

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_CARTAO_MASCARADO = re.compile(rf"{re.escape(MARCA_MASCARA)} ?\d{{4}}")
_CPF_FORMATADO = re.compile(r"(?<![\d.])\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")
_ONZE_DIGITOS = re.compile(r"(?<![\d.,])\d{11}(?!\d)")
_TELEFONE = re.compile(
    r"(?<![\d.,])(?<!R\$)(?<!R\$ )"
    r"(?:\+?55[\s-]?)?(?:\(\d{2}\)\s?|\d{2}[\s-]?)?9?\d{4}[\s-]?\d{4}(?!\d)"
)
_PARTICULAS = frozenset({"da", "de", "do", "das", "dos", "e"})
_MARCADOR_CLIENTE = "[cliente]"
_MARCADORES_JUNTOS = re.compile(
    rf"{re.escape(_MARCADOR_CLIENTE)}(?:\s+(?:d[aeo]s?\s+|e\s+)?){re.escape(_MARCADOR_CLIENTE)}"
)


def _cpf_valido(digitos: str) -> bool:
    if len(set(digitos)) == 1:
        return False
    for tamanho in (9, 10):
        soma = sum(int(d) * (tamanho + 1 - i) for i, d in enumerate(digitos[:tamanho]))
        if (soma * 10 % 11) % 10 != int(digitos[tamanho]):
            return False
    return True


def _trocar_onze_digitos(m: re.Match[str]) -> str:
    return "[cpf]" if _cpf_valido(m.group(0)) else "[telefone]"


def _normalizar_com_mapa(texto: str) -> tuple[str, list[int]]:
    """Texto sem acento e em minusculas + a posicao original de cada caractere."""
    saida: list[str] = []
    mapa: list[int] = []
    for i, c in enumerate(texto):
        for d in unicodedata.normalize("NFD", c):
            if unicodedata.combining(d):
                continue
            for baixo in d.lower():
                saida.append(baixo)
                mapa.append(i)
    return "".join(saida), mapa


def _palavras_dos_nomes(nomes: Sequence[str]) -> list[str]:
    palavras: set[str] = set()
    for nome in nomes:
        for palavra in re.findall(r"\w+", _normalizar_com_mapa(nome)[0]):
            if len(palavra) >= 2 and palavra not in _PARTICULAS:
                palavras.add(palavra)
    return sorted(palavras, key=len, reverse=True)


def _trocar_nomes(texto: str, nomes: Sequence[str]) -> str:
    palavras = _palavras_dos_nomes(nomes)
    if not palavras:
        return texto
    normal, mapa = _normalizar_com_mapa(texto)
    alvo = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(p) for p in palavras) + r")(?!\w)")
    trocas = [(mapa[m.start()], mapa[m.end() - 1] + 1) for m in alvo.finditer(normal)]
    for inicio, fim in reversed(trocas):
        texto = f"{texto[:inicio]}{_MARCADOR_CLIENTE}{texto[fim:]}"
    # "Maria da Silva" vira um marcador so (palavras separadas so por espaco ou particula).
    anterior = None
    while anterior != texto:
        anterior = texto
        texto = _MARCADORES_JUNTOS.sub(_MARCADOR_CLIENTE, texto)
    return texto


def anonimizar(texto: str, nomes: Sequence[str] = ()) -> str:
    texto = _EMAIL.sub("[email]", texto)
    texto = _CARTAO_MASCARADO.sub("[cartao]", mascarar_cartao(texto))
    texto = _CPF_FORMATADO.sub("[cpf]", texto)
    texto = _ONZE_DIGITOS.sub(_trocar_onze_digitos, texto)
    texto = _TELEFONE.sub("[telefone]", texto)
    return _trocar_nomes(texto, nomes)
