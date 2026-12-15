"""Rotas do interruptor da IA da loja (spec 044): o dono (e o admin, ao abrir a loja) pausa e
religa a IA em Ajustes, sem mexer na liberacao da equipe."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.onboarding.ia_loja import CasosIaLoja, EstadoIa
from app.domain.onboarding import SituacaoAgente
from app.infra.dependencias import get_casos_ia_loja, get_session, loja_autorizada_admin_altera

router = APIRouter(tags=["onboarding"], dependencies=[Depends(loja_autorizada_admin_altera)])

Casos = Annotated[CasosIaLoja, Depends(get_casos_ia_loja)]
Sessao = Annotated[AsyncSession, Depends(get_session)]


class IaLojaSchema(BaseModel):
    situacao: SituacaoAgente
    pausada: bool
    ligada: bool
    """A IA atende de fato: loja liberada pela equipe e sem a pausa do dono."""


class PausaIn(BaseModel):
    pausada: bool


def _out(e: EstadoIa) -> IaLojaSchema:
    return IaLojaSchema(situacao=e.situacao, pausada=e.pausada, ligada=e.ligada)


@router.get(
    "/lojas/{loja_id}/ia",
    response_model=IaLojaSchema,
    responses={404: {"description": "Loja nao encontrada."}},
)
async def ler_ia(loja_id: UUID, casos: Casos) -> IaLojaSchema:
    return _out(await casos.ler(loja_id))


@router.put(
    "/lojas/{loja_id}/ia",
    response_model=IaLojaSchema,
    responses={404: {"description": "Loja nao encontrada."}},
)
async def definir_pausa(
    loja_id: UUID, corpo: PausaIn, casos: Casos, sessao: Sessao
) -> IaLojaSchema:
    estado = await casos.definir_pausa(loja_id, pausada=corpo.pausada)
    await sessao.commit()
    return _out(estado)
