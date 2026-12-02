"""Schemas da API das fotos do estoque."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel


class FotoSchema(BaseModel):
    id: UUID
    modelo: str
    cor: str | None
    sku: str | None
    midia_url: str
    ordem: int


class FotosSchema(BaseModel):
    fotos: list[FotoSchema]
