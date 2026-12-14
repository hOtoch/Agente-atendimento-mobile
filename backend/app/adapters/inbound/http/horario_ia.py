"""Rotas REST do horario de atendimento da IA (card em Ajustes do painel)."""

from __future__ import annotations

from datetime import time
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.inbound.http.schemas_horario_ia import DiaHorarioIaSchema, HorarioIaSchema
from app.application.horario_ia import ConfigurarHorarioIa, EntradaDia, EntradaHorarioIa
from app.domain.horario_ia import HorarioIa
from app.infra.dependencias import (
    get_configurar_horario_ia,
    get_session,
    loja_autorizada_admin_altera,
)

router = APIRouter(tags=["config"], dependencies=[Depends(loja_autorizada_admin_altera)])

Casos = Annotated[ConfigurarHorarioIa, Depends(get_configurar_horario_ia)]
Sessao = Annotated[AsyncSession, Depends(get_session)]

# Grade que a tela mostra em 24h, como ponto de partida para quem escolher "horario proprio".
_PADRAO = tuple(
    DiaHorarioIaSchema(aberto=True, inicio=time(9, 0), fim=time(18, 0)) for _ in range(5)
) + tuple(DiaHorarioIaSchema(aberto=False) for _ in range(2))


def _out(h: HorarioIa) -> HorarioIaSchema:
    if h.dias is None:
        return HorarioIaSchema(modo="24h", dias=list(_PADRAO))
    return HorarioIaSchema(
        modo="proprio",
        dias=[
            DiaHorarioIaSchema(aberto=False)
            if f is None
            else DiaHorarioIaSchema(aberto=True, inicio=f.inicio, fim=f.fim)
            for f in h.dias
        ],
    )


def _entrada(c: HorarioIaSchema) -> EntradaHorarioIa:
    return EntradaHorarioIa(
        modo=c.modo,
        dias=tuple(EntradaDia(d.aberto, d.inicio, d.fim) for d in c.dias),
    )


@router.get("/lojas/{loja_id}/config/horario-ia", response_model=HorarioIaSchema)
async def obter_horario_ia(loja_id: UUID, casos: Casos) -> HorarioIaSchema:
    return _out(await casos.obter(loja_id))


@router.put("/lojas/{loja_id}/config/horario-ia", response_model=HorarioIaSchema)
async def atualizar_horario_ia(
    loja_id: UUID, corpo: HorarioIaSchema, casos: Casos, sessao: Sessao
) -> HorarioIaSchema:
    horario = await casos.atualizar(loja_id, _entrada(corpo))
    await sessao.commit()
    return _out(horario)
