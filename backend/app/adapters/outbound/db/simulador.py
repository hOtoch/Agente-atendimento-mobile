"""Localizador do lead de uma sessao do Simulador no Postgres (#160)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.models import Lead

CANAL_SIMULADOR = "webchat"


class LocalizadorLeadSimuladorSql:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lead_da_sessao(self, loja_id: UUID, sessao: str) -> UUID | None:
        achado = await self._session.execute(
            select(Lead.id).where(
                Lead.loja_id == loja_id,
                Lead.canal == CANAL_SIMULADOR,
                Lead.telefone == sessao,
            )
        )
        return achado.scalar_one_or_none()
