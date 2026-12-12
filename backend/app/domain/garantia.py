"""Garantia da loja: o que esta cadastrado e se uma frase da IA diz outra coisa (spec 029).

A garantia e um dado da loja (`perfil_loja`): a IA repete, nunca inventa. Aqui o codigo confere a
frase final contra o cadastro; so conta prazo (dias, semanas, meses ou anos) dito a ate 6 palavras
de "garantia", para "a bateria dura 1 dia" passar. "1 ano" e "12 meses" sao o mesmo prazo.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from app.domain.intencoes import garantias_da_loja

PALAVRAS_DE_DISTANCIA = 6
"""Quantas palavras podem separar o prazo da palavra "garantia" para ele contar."""

_DIAS_POR_UNIDADE = {"dia": 1, "semana": 7, "mes": 30, "ano": 360}
_UNIDADE = re.compile(r"(dia|semana|mes|ano)(?:s|es)?")
_PALAVRA = re.compile(r"\d+|[^\W\d_]+")
_NUMEROS_POR_EXTENSO = {
    "um": 1,
    "uma": 1,
    "dois": 2,
    "duas": 2,
    "tres": 3,
    "quatro": 4,
    "cinco": 5,
    "seis": 6,
    "sete": 7,
    "oito": 8,
    "nove": 9,
    "dez": 10,
    "doze": 12,
    "quinze": 15,
    "trinta": 30,
    "sessenta": 60,
    "noventa": 90,
}


@dataclass(frozen=True, slots=True)
class CadastroGarantia:
    """Os tres campos do perfil da loja: o texto geral (antigo) e o de cada tipo."""

    geral: str | None
    novo: str | None
    seminovo: str | None

    def textos(self) -> list[str]:
        return [t for t in (self.geral, self.novo, self.seminovo) if t and t.strip()]


def garantia_cadastrada(c: CadastroGarantia) -> bool:
    """Tem garantia para os dois tipos: o texto geral, ou o do novo e o do seminovo."""
    geral = bool((c.geral or "").strip())
    return geral or (bool((c.novo or "").strip()) and bool((c.seminovo or "").strip()))


def garantia_divergente(frase: str, c: CadastroGarantia) -> bool:
    """A frase cita um prazo de garantia que nenhum campo do cadastro tem.

    Sem cadastro (ou com texto sem prazo, como "garantia de fabrica"), qualquer prazo dito junto
    da palavra "garantia" diverge: a IA nao tem de onde tirar o numero.
    """
    citados = _prazos_perto_de_garantia(frase)
    if not citados:
        return False
    cadastrados: set[int] = set()
    for texto in c.textos():
        cadastrados.update(dias for dias, _ in _prazos(_palavras(texto)))
    return any(dias not in cadastrados for dias in citados)


def frase_da_garantia(c: CadastroGarantia) -> str | None:
    """A garantia cadastrada em frase pronta ("Garantia: 90 dias."); None se nao ha cadastro."""
    itens = garantias_da_loja(
        garantia=c.geral, garantia_novo=c.novo, garantia_seminovo=c.seminovo, condicao=None
    )
    if not itens:
        return None
    return " ".join(f"{rotulo}: {texto.rstrip('. ')}." for rotulo, texto in itens)


def _palavras(texto: str) -> list[str]:
    sem_acento = unicodedata.normalize("NFKD", texto.lower())
    limpo = "".join(ch for ch in sem_acento if not unicodedata.combining(ch))
    return _PALAVRA.findall(limpo)


def _prazos(palavras: list[str]) -> list[tuple[int, int]]:
    """`(prazo em dias, posicao do numero)` de cada "<numero> <unidade>"."""
    achados: list[tuple[int, int]] = []
    for i in range(len(palavras) - 1):
        numero = palavras[i]
        quantidade = int(numero) if numero.isdigit() else _NUMEROS_POR_EXTENSO.get(numero)
        unidade = _UNIDADE.fullmatch(palavras[i + 1])
        if quantidade is not None and unidade is not None:
            achados.append((quantidade * _DIAS_POR_UNIDADE[unidade.group(1)], i))
    return achados


def _prazos_perto_de_garantia(frase: str) -> list[int]:
    palavras = _palavras(frase)
    posicoes = [i for i, p in enumerate(palavras) if p.startswith("garantia")]
    return [
        dias
        for dias, i in _prazos(palavras)
        if any(abs(i - g) - 1 <= PALAVRAS_DE_DISTANCIA for g in posicoes)
    ]
