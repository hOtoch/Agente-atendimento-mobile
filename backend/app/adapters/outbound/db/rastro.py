"""Repositorios Postgres do rastro de turnos (#108).

`RastroSql` grava e limpa abrindo a PROPRIA sessao (o rastro nunca divide transacao com o
turno: uma falha aqui nao suja a sessao do atendimento). `LeitorRastroSql` serve a rota.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.models import Lead, RastroTurnoRow
from app.application.painel.rastro import TurnoRastro


class RastroSql:
    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = factory

    async def gravar(
        self, *, loja_id: UUID, lead_id: UUID, conversa_id: UUID, dados: dict[str, Any]
    ) -> None:
        async with self._factory() as session:
            rodada = (
                await session.execute(
                    select(func.coalesce(func.max(RastroTurnoRow.rodada), 0) + 1).where(
                        RastroTurnoRow.lead_id == lead_id
                    )
                )
            ).scalar_one()
            session.add(
                RastroTurnoRow(
                    loja_id=loja_id,
                    lead_id=lead_id,
                    conversa_id=conversa_id,
                    rodada=rodada,
                    dados=dados,
                )
            )
            await session.commit()

    async def apagar_anteriores_a(self, limite: datetime) -> int:
        async with self._factory() as session:
            resultado = await session.execute(
                delete(RastroTurnoRow).where(RastroTurnoRow.criado_em < limite)
            )
            await session.commit()
            return int(resultado.rowcount or 0)  # type: ignore[attr-defined]


class LeitorRastroSql:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lead_existe(self, loja_id: UUID, lead_id: UUID) -> bool:
        achado = await self._session.execute(
            select(Lead.id).where(Lead.id == lead_id, Lead.loja_id == loja_id)
        )
        return achado.scalar_one_or_none() is not None

    async def listar(self, loja_id: UUID, lead_id: UUID, limite: int) -> list[TurnoRastro]:
        linhas = (
            await self._session.execute(
                select(RastroTurnoRow)
                .where(RastroTurnoRow.loja_id == loja_id, RastroTurnoRow.lead_id == lead_id)
                .order_by(RastroTurnoRow.criado_em.desc(), RastroTurnoRow.rodada.desc())
                .limit(limite)
            )
        ).scalars()
        return [
            TurnoRastro(
                id=r.id,
                conversa_id=r.conversa_id,
                rodada=r.rodada,
                criado_em=r.criado_em,
                dados=r.dados,
            )
            for r in reversed(list(linhas))
        ]
