"""Rotas REST do horario de funcionamento da loja (card em Ajustes do painel)."""

from __future__ import annotations

from datetime import time
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.inbound.http.schemas_horario_loja import (
    DiaHorarioLojaSchema,
    HorarioLojaEntradaSchema,
    HorarioLojaSchema,
)
from app.adapters.outbound.db.config import RepositorioHorarioLojaSql, RepositorioLojasSql
from app.application.horario_ia import EntradaDia
from app.application.horario_loja import (
    ConfigurarHorarioLoja,
    EntradaHorarioLoja,
    HorarioDaLoja,
)
from app.infra.dependencias import get_session, loja_autorizada_admin_altera

router = APIRouter(tags=["config"], dependencies=[Depends(loja_autorizada_admin_altera)])


def get_configurar_horario_loja(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ConfigurarHorarioLoja:
    return ConfigurarHorarioLoja(RepositorioLojasSql(session), RepositorioHorarioLojaSql(session))


Casos = Annotated[ConfigurarHorarioLoja, Depends(get_configurar_horario_loja)]
Sessao = Annotated[AsyncSession, Depends(get_session)]

# Grade de exemplo da tela quando a loja ainda nao cadastrou o horario.
_EXEMPLO = (
    *(DiaHorarioLojaSchema(aberto=True, inicio=time(9, 0), fim=time(18, 0)) for _ in range(5)),
    DiaHorarioLojaSchema(aberto=True, inicio=time(9, 0), fim=time(13, 0)),
    DiaHorarioLojaSchema(aberto=False),
)


def _out(h: HorarioDaLoja) -> HorarioLojaSchema:
    if h.grade is None:
        return HorarioLojaSchema(
            cadastrado=False,
            dias=list(_EXEMPLO),
            observacao=h.observacao,
            texto_antigo=h.texto_antigo,
        )
    return HorarioLojaSchema(
        cadastrado=True,
        dias=[
            DiaHorarioLojaSchema(aberto=False)
            if f is None
            else DiaHorarioLojaSchema(aberto=True, inicio=f.abre, fim=f.fecha)
            for f in h.grade.dias
        ],
        observacao=h.grade.observacao,
        texto_antigo=None,
    )


def _entrada(c: HorarioLojaEntradaSchema) -> EntradaHorarioLoja:
    return EntradaHorarioLoja(
        dias=tuple(EntradaDia(d.aberto, d.inicio, d.fim) for d in c.dias),
        observacao=c.observacao,
    )


@router.get("/lojas/{loja_id}/config/horario-loja", response_model=HorarioLojaSchema)
async def obter_horario_loja(loja_id: UUID, casos: Casos) -> HorarioLojaSchema:
    return _out(await casos.obter(loja_id))


@router.put("/lojas/{loja_id}/config/horario-loja", response_model=HorarioLojaSchema)
async def atualizar_horario_loja(
    loja_id: UUID, corpo: HorarioLojaEntradaSchema, casos: Casos, sessao: Sessao
) -> HorarioLojaSchema:
    horario = await casos.atualizar(loja_id, _entrada(corpo))
    await sessao.commit()
    return _out(horario)
