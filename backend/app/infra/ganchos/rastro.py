"""Fabricas do rastro do turno (dono: #108): observador da rodada e limpeza periodica."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.application.agente.turno import ObservadorRodada
from app.application.agente.turno import rastro as rastro_turno
from app.infra.settings import Settings


def criar(factory: async_sessionmaker[AsyncSession], settings: Settings) -> ObservadorRodada:
    return rastro_turno.observar


def criar_limpeza(
    factory: async_sessionmaker[AsyncSession], settings: Settings
) -> Callable[[], Awaitable[int]]:
    """Limpeza do `limpar_rastros_cron`: devolve quantos rastros apagou (no-op: 0)."""

    async def limpar() -> int:
        return 0

    return limpar
