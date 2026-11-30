"""Fabricas do vigia do silencio da IA (dono: #98): gancho pos-registro e job do worker."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.application import vigia as casos_vigia
from app.application.entrada import AposRegistrar
from app.application.entrada import vigia as vigia_entrada
from app.infra.settings import Settings


def criar(factory: async_sessionmaker[AsyncSession], settings: Settings) -> AposRegistrar:
    return vigia_entrada.processar


def criar_job(
    factory: async_sessionmaker[AsyncSession], settings: Settings
) -> Callable[[UUID, UUID], Awaitable[None]]:
    """Executor do `vigia_job(conversa_id, mensagem_id)` do worker."""
    return casos_vigia.vigiar
