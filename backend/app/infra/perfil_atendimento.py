"""Perfil de atendimento na infra: a consulta do onboarding.

Desde a spec 045 o perfil vale na hora, sem teste automatico: nao ha fila, job nem varredura.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.perfil_atendimento import RepositorioPerfisSql


class ConsultaPerfilSql:
    """`ConsultaPerfilAtendimento`: a loja tem alguma versao (de qualquer situacao)?"""

    def __init__(self, session: AsyncSession) -> None:
        self._repo = RepositorioPerfisSql(session)

    async def tem_versao(self, loja_id: UUID) -> bool:
        return bool(await self._repo.versoes(loja_id))
