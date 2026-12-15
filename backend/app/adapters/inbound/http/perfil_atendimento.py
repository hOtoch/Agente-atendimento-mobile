"""Rotas do perfil de atendimento ("Como sua loja atende"): estado, nova versao, ativar e desativar.

O envio e JSON (o formulario mais o aceite). A versao vale na hora, sem teste: a anterior vira
`substituido`. 422 no formulario invalido ou sem o aceite (caminho `aceite`).
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.inbound.http.schemas_perfil_atendimento import (
    EstadoPerfilSchema,
    NovaVersaoPerfilSchema,
)
from app.application.auth.modelos import SessaoAtual
from app.application.perfil_atendimento.casos_de_uso import CasosPerfilDono
from app.infra.dependencias import (
    get_casos_perfil_dono,
    get_session,
    loja_autorizada_admin_altera,
)

router = APIRouter(
    prefix="/lojas/{loja_id}/perfil-atendimento",
    tags=["perfil-atendimento"],
    dependencies=[Depends(loja_autorizada_admin_altera)],
)

Casos = Annotated[CasosPerfilDono, Depends(get_casos_perfil_dono)]
Sessao = Annotated[AsyncSession, Depends(get_session)]
Autorizada = Annotated[SessaoAtual, Depends(loja_autorizada_admin_altera)]


@router.get("", response_model=EstadoPerfilSchema)
async def obter_estado(loja_id: UUID, casos: Casos) -> EstadoPerfilSchema:
    return EstadoPerfilSchema.de_dominio(await casos.estado(loja_id))


@router.post(
    "/versoes",
    status_code=201,
    response_model=EstadoPerfilSchema,
    summary="Envia o formulario do perfil: com o aceite, vale na hora (sem teste)",
    responses={
        422: {
            "description": (
                "Formulario invalido (valor, numero, promocao ou palavrao) ou sem o aceite "
                "(caminho `aceite`)."
            )
        },
    },
)
async def enviar_versao(
    loja_id: UUID, corpo: NovaVersaoPerfilSchema, casos: Casos, db: Sessao, atual: Autorizada
) -> EstadoPerfilSchema:
    estado = await casos.enviar_versao(
        loja_id, corpo.para_dominio(), corpo.aceite, enviado_por=atual.usuario_id
    )
    await db.commit()
    return EstadoPerfilSchema.de_dominio(estado)


@router.post("/ativar", response_model=EstadoPerfilSchema, summary="Liga o perfil da loja")
async def ativar(loja_id: UUID, casos: Casos, db: Sessao) -> EstadoPerfilSchema:
    estado = await casos.ativar(loja_id)
    await db.commit()
    return EstadoPerfilSchema.de_dominio(estado)


@router.post(
    "/desativar", response_model=EstadoPerfilSchema, summary="Volta ao atendimento padrao da Power"
)
async def desativar(loja_id: UUID, casos: Casos, db: Sessao) -> EstadoPerfilSchema:
    estado = await casos.desativar(loja_id)
    await db.commit()
    return EstadoPerfilSchema.de_dominio(estado)
