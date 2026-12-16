"""Schemas da gestao de acessos da loja (spec 046)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.acesso import Papel


class AcessoSchema(BaseModel):
    usuario_id: UUID
    email: str
    papel: Papel
    nome: str | None
    vendedor_id: UUID | None
    vendedor_nome: str | None
    ativo: bool
    ultimo_login_em: datetime | None


class AcessosSchema(BaseModel):
    acessos: list[AcessoSchema]


class DarAcessoIn(BaseModel):
    email: str = Field(min_length=1, max_length=320)
    papel: Papel
    vendedor_id: UUID | None = None
    nome: str | None = Field(default=None, max_length=200)


class AcessoCriadoSchema(BaseModel):
    acesso: AcessoSchema
    senha_provisoria: str
    """Aparece so nesta resposta: o servidor guarda apenas o hash."""


class SenhaProvisoriaSchema(BaseModel):
    senha_provisoria: str
