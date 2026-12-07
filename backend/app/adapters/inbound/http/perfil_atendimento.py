"""Rotas do perfil de atendimento ("Como sua loja atende"): estado, nova versao, ativar e desativar.

O envio e JSON (so o formulario). A versao nasce `em_teste` e o worker roda o teste sozinho:
o job so e enfileirado depois do commit. 422 no formulario invalido, 429 no quarto envio do dia.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.inbound.http.schemas_perfil_atendimento import (
    EnvioPerfilSchema,
    EstadoPerfilSchema,
    RespostasAtendimentoSchema,
)
from app.application.perfil_atendimento.casos_de_uso import CasosPerfilDono, LimiteDeTestesAtingido
from app.infra.dependencias import (
    get_casos_perfil_dono,
    get_fila_teste_perfil,
    get_session,
    loja_autorizada_admin_altera,
)
from app.infra.perfil_atendimento import FilaTesteAposCommit

router = APIRouter(
    prefix="/lojas/{loja_id}/perfil-atendimento",
    tags=["perfil-atendimento"],
    dependencies=[Depends(loja_autorizada_admin_altera)],
)

Casos = Annotated[CasosPerfilDono, Depends(get_casos_perfil_dono)]
Sessao = Annotated[AsyncSession, Depends(get_session)]
Fila = Annotated[FilaTesteAposCommit, Depends(get_fila_teste_perfil)]


@router.get("", response_model=EstadoPerfilSchema)
async def obter_estado(loja_id: UUID, casos: Casos) -> EstadoPerfilSchema:
    return EstadoPerfilSchema.de_dominio(await casos.estado(loja_id))


@router.post(
    "/versoes",
    status_code=201,
    response_model=EnvioPerfilSchema,
    summary="Envia o formulario do perfil: nasce em teste e o teste automatico comeca sozinho",
    responses={
        422: {"description": "Formulario invalido (valor, numero, promocao ou palavrao)."},
        429: {"description": "A loja ja enviou 3 perfis hoje (dia de Brasilia)."},
    },
)
async def enviar_versao(
    loja_id: UUID, respostas: RespostasAtendimentoSchema, casos: Casos, db: Sessao, fila: Fila
) -> EnvioPerfilSchema | JSONResponse:
    try:
        await casos.enviar_versao(loja_id, respostas.para_dominio())
    except LimiteDeTestesAtingido as exc:
        corpo = {"erros": [{"caminho": "limite", "mensagem": str(exc)}]}
        return JSONResponse(corpo, status_code=429)
    estado = await casos.estado(loja_id)
    await db.commit()
    await fila.liberar()  # so depois do commit: o worker precisa achar a versao
    return EnvioPerfilSchema(**EstadoPerfilSchema.de_dominio(estado).model_dump())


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
