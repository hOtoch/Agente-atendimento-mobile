"""Fabricas do rastro do turno (dono: #108): observador da rodada e limpeza periodica."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.rastro import RastroSql
from app.application.agente.turno import ObservadorRodada
from app.application.agente.turno import rastro as rastro_turno
from app.infra.settings import Settings


def criar(factory: async_sessionmaker[AsyncSession], settings: Settings) -> ObservadorRodada:
    """Observador sempre ligado: grava o rastro de cada rodada no Postgres."""
    return rastro_turno.criar_observador(
        RastroSql(factory), limite_saida_bytes=settings.rastro_saida_kb * 1024
    )


def criar_limpeza(
    factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    agora: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> Callable[[], Awaitable[int]]:
    """Limpeza do `limpar_rastros_cron`: apaga os rastros com mais de `RASTRO_DIAS` dias."""
    repositorio = RastroSql(factory)

    async def limpar() -> int:
        return await repositorio.apagar_anteriores_a(agora() - timedelta(days=settings.rastro_dias))

    return limpar
