"""Foto do aparelho: qual foto mostrar ao cliente para o item escolhido (sem IO).

A loja sobe fotos por SKU (foto real do seminovo), por modelo + cor (o padrao) ou so por modelo.
Para um item, vale a mais especifica: SKU, depois modelo + cor, depois o modelo.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from app.domain.catalogo import chave_cor
from app.domain.estoque import ItemEstoque
from app.domain.valores import ModeloAparelho

LIMITE_FOTOS_POR_ITEM: Final = 3
"""Fotos por destino (SKU, ou modelo + cor, ou modelo)."""


@dataclass(frozen=True, slots=True)
class Foto:
    """Uma foto da loja. `sku` e `cor` nulos = ela vale para o modelo todo."""

    id: UUID
    modelo: str
    cor: str | None
    sku: str | None
    midia_url: str
    ordem: int = 0


def _sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()


def chave_modelo(texto: str) -> str:
    """Chave de comparacao do modelo ('iphone16' e 'iPhone 16' dao a mesma)."""
    limpo = " ".join(texto.split())
    if not limpo:
        return ""
    return " ".join(_sem_acento(ModeloAparelho.de(limpo).nome).lower().split())


def chave_sku(texto: str | None) -> str:
    return " ".join((texto or "").split()).casefold()


def _chave_cor(cor: str | None, modelo: str) -> str:
    if not cor or not cor.strip() or not modelo.strip():
        return ""
    return chave_cor(cor, ModeloAparelho.de(modelo))


def chave_destino(modelo: str, cor: str | None, sku: str | None) -> tuple[str, str]:
    """Identifica para quem a foto vale: o SKU, ou modelo + cor, ou so o modelo.

    O limite de `LIMITE_FOTOS_POR_ITEM` conta por destino.
    """
    if chave_sku(sku):
        return ("sku", chave_sku(sku))
    return ("modelo", f"{chave_modelo(modelo)}|{_chave_cor(cor, modelo)}")


def escolher_foto(
    item: ItemEstoque, fotos: Sequence[Foto], *, exigir_cor: bool = False
) -> Foto | None:
    """A foto mais especifica do item (SKU, depois modelo + cor, depois modelo) ou `None`.

    Foto de outro SKU nunca serve (nem como foto do modelo). Com mais de uma no mesmo nivel,
    fica a de menor `ordem`. `exigir_cor` (o cliente pediu a foto de uma cor): so vale SKU ou
    modelo + cor, nunca a foto so do modelo (seria de outra cor).
    """
    sku = chave_sku(item.sku)
    modelo = chave_modelo(item.modelo.nome)
    cor = _chave_cor(item.cor, item.modelo.nome)

    por_sku: list[Foto] = []
    por_cor: list[Foto] = []
    por_modelo: list[Foto] = []
    for f in fotos:
        if chave_sku(f.sku):
            if chave_sku(f.sku) == sku:
                por_sku.append(f)
            continue
        if chave_modelo(f.modelo) != modelo:
            continue
        cor_da_foto = _chave_cor(f.cor, f.modelo)
        if not cor_da_foto:
            por_modelo.append(f)
        elif cor and cor_da_foto == cor:
            por_cor.append(f)
    niveis = (por_sku, por_cor) if exigir_cor else (por_sku, por_cor, por_modelo)
    for grupo in niveis:
        if grupo:
            return min(grupo, key=lambda f: f.ordem)
    return None
