"""Leitura dos eventos `ia_fora_do_horario` (spec 034): o aviso ao vendedor ja saiu no periodo?"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.models import Evento
from app.domain.horario_ia import EVENTO_FORA_DO_HORARIO


class LeituraAvisoForaDoHorarioSql:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def ja_avisou_desde(self, loja_id: UUID, lead_id: UUID, desde: datetime) -> bool:
        achou = await self._s.scalar(
            select(Evento.id)
            .where(
                Evento.loja_id == loja_id,
                Evento.lead_id == lead_id,
                Evento.tipo == EVENTO_FORA_DO_HORARIO,
                Evento.payload["avisou"].as_boolean().is_(True),
                Evento.criado_em >= desde,
            )
            .limit(1)
        )
        return achou is not None
