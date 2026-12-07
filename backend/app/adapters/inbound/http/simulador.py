"""Sessao do simulador do painel: chat web autenticado, que a IA responde antes da liberacao."""

from __future__ import annotations

import uuid
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.adapters.inbound.http.schemas_onboarding import SessaoSimuladorSchema
from app.adapters.inbound.http.schemas_painel import ErrosSchema
from app.adapters.inbound.http.schemas_simulador import DepuracaoSchema
from app.application.onboarding import SessoesSimulador
from app.application.simulador.depuracao import ConsultarDepuracao
from app.infra.dependencias import (
    get_consultar_depuracao,
    get_sessoes_simulador,
    loja_autorizada_admin_altera,
)

router = APIRouter(
    prefix="/lojas/{loja_id}/simulador",
    tags=["simulador"],
    dependencies=[Depends(loja_autorizada_admin_altera)],
)


@router.post(
    "/sessoes",
    status_code=201,
    response_model=SessaoSimuladorSchema,
    summary="Abre uma sessao do simulador (mesmo formato da sessao do webchat)",
)
async def criar_sessao(
    loja_id: UUID,
    simulador: Annotated[SessoesSimulador, Depends(get_sessoes_simulador)],
) -> SessaoSimuladorSchema:
    # uuid4().hex tem 32 chars: cabe no `SessaoPath` do webchat e em `leads.telefone`
    sessao = uuid.uuid4().hex
    await simulador.registrar(loja_id, sessao)
    return SessaoSimuladorSchema(sessao=sessao)


@router.get(
    "/sessoes/{sessao}/depuracao",
    response_model=DepuracaoSchema,
    summary="Ficha, estado bruto, rastro dos turnos e resumo de custo da sessao",
    responses={404: {"model": ErrosSchema, "description": "Sessao nao registrada."}},
)
async def depuracao(
    loja_id: UUID,
    sessao: str,
    casos: Annotated[ConsultarDepuracao, Depends(get_consultar_depuracao)],
) -> DepuracaoSchema:
    return DepuracaoSchema.de(await casos.consultar(loja_id, sessao))
