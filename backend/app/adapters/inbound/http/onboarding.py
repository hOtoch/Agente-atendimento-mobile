"""Rotas do onboarding guiado: estado, negocio, abas adiadas e envio para a liberacao."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.inbound.http.schemas_onboarding import (
    AdiadasIn,
    EstadoOnboardingSchema,
    RespostasNegocioSchema,
)
from app.application.onboarding import CasosOnboarding
from app.infra.dependencias import get_casos_onboarding, get_session, loja_autorizada_admin_altera

router = APIRouter(
    prefix="/lojas/{loja_id}/onboarding",
    tags=["onboarding"],
    dependencies=[Depends(loja_autorizada_admin_altera)],
)

Casos = Annotated[CasosOnboarding, Depends(get_casos_onboarding)]
Sessao = Annotated[AsyncSession, Depends(get_session)]

_RESPOSTAS: dict[int | str, dict[str, Any]] = {
    404: {"description": "Loja nao encontrada."},
    409: {"description": "Onboarding ja enviado, ou incompleto no envio."},
}


@router.get("", response_model=EstadoOnboardingSchema, responses={404: _RESPOSTAS[404]})
async def obter_estado(loja_id: UUID, casos: Casos) -> EstadoOnboardingSchema:
    return EstadoOnboardingSchema.de_dominio(await casos.estado(loja_id))


@router.put(
    "/negocio",
    response_model=EstadoOnboardingSchema,
    summary="Salva as respostas de 'Sobre o seu negocio' (parcial vale)",
    responses=_RESPOSTAS,
)
async def salvar_negocio(
    loja_id: UUID, corpo: RespostasNegocioSchema, casos: Casos, db: Sessao
) -> EstadoOnboardingSchema:
    estado = await casos.salvar_negocio(loja_id, corpo.para_dominio())
    await db.commit()
    return EstadoOnboardingSchema.de_dominio(estado)


@router.put(
    "/adiadas",
    response_model=EstadoOnboardingSchema,
    summary="Define o conjunto inteiro de abas deixadas para a reuniao",
    responses=_RESPOSTAS,
)
async def salvar_adiadas(
    loja_id: UUID, corpo: AdiadasIn, casos: Casos, db: Sessao
) -> EstadoOnboardingSchema:
    estado = await casos.salvar_adiadas(loja_id, frozenset(corpo.abas))
    await db.commit()
    return EstadoOnboardingSchema.de_dominio(estado)


@router.post(
    "/enviar",
    response_model=EstadoOnboardingSchema,
    summary="Envia o onboarding para a liberacao do agente",
    responses=_RESPOSTAS,
)
async def enviar(loja_id: UUID, casos: Casos, db: Sessao) -> EstadoOnboardingSchema:
    estado = await casos.enviar(loja_id)
    await db.commit()
    return EstadoOnboardingSchema.de_dominio(estado)
