"""Situacao das lojas com uma sessao curta por consulta (para ganchos sem sessao propria)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.onboarding import SituacaoLojasSql
from app.application.onboarding import ResumoLoja, SituacaoAtual
from app.domain.onboarding import SituacaoAgente


class SituacaoLojasPorFabrica:
    """Implementa `SituacaoLojas`: cada chamada abre e fecha a propria sessao (so leitura)."""

    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = factory

    async def obter(self, loja_id: UUID) -> SituacaoAtual | None:
        async with self._factory() as session:
            return await SituacaoLojasSql(session).obter(loja_id)

    async def definir(
        self, loja_id: UUID, situacao: SituacaoAgente, *, enviado_em: datetime | None = None
    ) -> None:
        async with self._factory() as session:
            await SituacaoLojasSql(session).definir(loja_id, situacao, enviado_em=enviado_em)
            await session.commit()

    async def definir_pausa(self, loja_id: UUID, pausada: bool) -> None:
        async with self._factory() as session:
            await SituacaoLojasSql(session).definir_pausa(loja_id, pausada)
            await session.commit()

    async def listar(self) -> list[ResumoLoja]:
        async with self._factory() as session:
            return await SituacaoLojasSql(session).listar()

    async def por_email(self, email: str) -> UUID | None:
        async with self._factory() as session:
            return await SituacaoLojasSql(session).por_email(email)
