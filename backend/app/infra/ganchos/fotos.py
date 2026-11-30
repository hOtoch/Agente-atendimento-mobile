"""Fabrica do repositorio de fotos do estoque (dono: #127). No-op: sem repositorio (None)."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.application.fotos import RepositorioFotos
from app.infra.settings import Settings


def criar(factory: async_sessionmaker[AsyncSession], settings: Settings) -> RepositorioFotos | None:
    return None
