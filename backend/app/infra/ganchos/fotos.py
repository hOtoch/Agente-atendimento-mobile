"""Fabrica do repositorio de fotos do estoque (dono: #127): le o Postgres com sessao propria."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.fotos import RepositorioFotosSqlIsolado
from app.application.fotos import RepositorioFotos
from app.infra.settings import Settings


def criar(factory: async_sessionmaker[AsyncSession], settings: Settings) -> RepositorioFotos:
    """Fotos da ferramenta `enviar_foto`: uma sessao por consulta, nunca a do turno."""
    return RepositorioFotosSqlIsolado(factory)
