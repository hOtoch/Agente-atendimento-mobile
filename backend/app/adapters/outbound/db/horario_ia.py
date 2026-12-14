"""Repositorio Postgres do horario da IA (spec 034): sem linha = 24h; 24h apaga a linha."""

from __future__ import annotations

from datetime import time
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.models import HorarioIaRow
from app.domain.horario_ia import FaixaIa, HorarioIa

_FORMATO = "%H:%M"


class RepositorioHorarioIaSql:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def obter(self, loja_id: UUID) -> HorarioIa:
        row = await self._s.get(HorarioIaRow, loja_id, populate_existing=True)
        if row is None:
            return HorarioIa.vinte_e_quatro_horas()
        return HorarioIa(tuple(_faixa(d) for d in row.dias))

    async def salvar(self, loja_id: UUID, horario: HorarioIa) -> None:
        if horario.dias is None:
            await self._s.execute(delete(HorarioIaRow).where(HorarioIaRow.loja_id == loja_id))
            return
        dias = [
            None
            if f is None
            else {"inicio": f.inicio.strftime(_FORMATO), "fim": f.fim.strftime(_FORMATO)}
            for f in horario.dias
        ]
        stmt = insert(HorarioIaRow).values(loja_id=loja_id, dias=dias)
        await self._s.execute(
            stmt.on_conflict_do_update(
                index_elements=[HorarioIaRow.loja_id],
                set_={"dias": dias, "atualizado_em": func.now()},
            )
        )


def _faixa(dia: dict[str, Any] | None) -> FaixaIa | None:
    if dia is None:
        return None
    return FaixaIa(time.fromisoformat(str(dia["inicio"])), time.fromisoformat(str(dia["fim"])))
