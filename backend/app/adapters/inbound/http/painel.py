"""Rotas do painel do vendedor: kanban, detalhe, movimentos, handoff, mensagens e SSE."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.inbound.http import schemas_painel as s
from app.adapters.inbound.http import schemas_rastro as sr
from app.adapters.inbound.http.sse import SSE_HEADERS, eventos_sse
from app.adapters.outbound.barramento.painel import topico_painel
from app.adapters.outbound.db.rastro import LeitorRastroSql
from app.application.canal import BarramentoMensagens
from app.application.config.modelos import ErroCampo, ErrosDeValidacao, LojaNaoEncontrada
from app.application.config.portas import RepositorioLojas
from app.application.painel.casos_de_uso import CasosPainel
from app.application.painel.rastro import LIMITE_PADRAO, ConsultarRastro
from app.infra.dependencias import (
    get_barramento,
    get_casos_painel,
    get_lojas,
    get_lojas_antes_do_stream,
    get_session,
    loja_autorizada,
    loja_autorizada_equipe,
)

router = APIRouter(
    prefix="/lojas/{loja_id}", tags=["painel"], dependencies=[Depends(loja_autorizada_equipe)]
)

Casos = Annotated[CasosPainel, Depends(get_casos_painel)]
Lojas = Annotated[RepositorioLojas, Depends(get_lojas)]


def get_consultar_rastro(session: Annotated[AsyncSession, Depends(get_session)]) -> ConsultarRastro:
    return ConsultarRastro(LeitorRastroSql(session))


CasosRastro = Annotated[ConsultarRastro, Depends(get_consultar_rastro)]


async def _exigir_loja(lojas: RepositorioLojas, loja_id: UUID) -> None:
    if not await lojas.existe(loja_id):
        raise LojaNaoEncontrada(loja_id)


@router.get(
    "/leads",
    response_model=s.KanbanSchema,
    summary="Leads agrupados por etapa",
    responses={404: {"model": s.ErrosSchema}},
)
async def listar_leads(loja_id: UUID, casos: Casos, lojas: Lojas) -> s.KanbanSchema:
    await _exigir_loja(lojas, loja_id)
    return s.KanbanSchema.de(await casos.kanban(loja_id))


@router.get(
    "/leads/{lead_id}",
    response_model=s.DetalheLeadSchema,
    summary="Detalhe do lead",
    responses={404: {"model": s.ErrosSchema}},
)
async def detalhe_lead(loja_id: UUID, lead_id: UUID, casos: Casos) -> s.DetalheLeadSchema:
    return s.DetalheLeadSchema.de(await casos.detalhe(loja_id, lead_id))


@router.post(
    "/leads/{lead_id}/etapa",
    response_model=s.CardLeadSchema,
    summary="Mover o lead de etapa (manual, pelo vendedor)",
    responses={
        404: {"model": s.ErrosSchema},
        409: {"model": s.ErrosSchema, "description": "Movimento recusado pelo kanban."},
    },
)
async def mover_etapa(
    loja_id: UUID, lead_id: UUID, corpo: s.MoverEtapaIn, casos: Casos
) -> s.CardLeadSchema:
    return s.CardLeadSchema.de(await casos.mover_etapa(loja_id, lead_id, corpo.etapa))


@router.post(
    "/leads/{lead_id}/assumir",
    response_model=s.CardLeadSchema,
    summary="Vendedor assume a conversa (a IA fica em silencio)",
    responses={404: {"model": s.ErrosSchema}, 409: {"model": s.ErrosSchema}},
)
async def assumir(
    loja_id: UUID, lead_id: UUID, corpo: s.AssumirIn, casos: Casos
) -> s.CardLeadSchema:
    if corpo.vendedor_id is None:  # a semantica sem o campo (assumir como o login) vem na EQ-335
        raise ErrosDeValidacao([ErroCampo("vendedor_id", "Informe o vendedor que assume.")])
    return s.CardLeadSchema.de(await casos.assumir(loja_id, lead_id, corpo.vendedor_id))


@router.post(
    "/leads/{lead_id}/devolver",
    response_model=s.CardLeadSchema,
    summary="Devolve a conversa para a IA",
    responses={404: {"model": s.ErrosSchema}, 409: {"model": s.ErrosSchema}},
)
async def devolver(loja_id: UUID, lead_id: UUID, casos: Casos) -> s.CardLeadSchema:
    return s.CardLeadSchema.de(await casos.devolver(loja_id, lead_id))


@router.delete(
    "/leads/{lead_id}",
    status_code=204,
    summary="Reseta a conversa: apaga o lead, as mensagens e a memoria da IA",
    description=(
        "Nao tem volta. Se o cliente escrever de novo, nasce um lead novo e a IA recomeca do "
        "zero. Eventos de metricas ficam, desvinculados do lead. Publica `LeadRemovido` no SSE."
    ),
    responses={404: {"model": s.ErrosSchema}},
    # so o gerente: o vendedor nao apaga conversa (a guarda de equipe do router tambem roda)
    dependencies=[Depends(loja_autorizada)],
)
async def resetar(loja_id: UUID, lead_id: UUID, casos: Casos) -> Response:
    await casos.resetar(loja_id, lead_id)
    return Response(status_code=204)


@router.post(
    "/leads/{lead_id}/mensagens",
    status_code=201,
    response_model=s.EnvioMensagemSchema,
    summary="Envia uma mensagem como vendedor (exige ter assumido a conversa)",
    responses={404: {"model": s.ErrosSchema}, 409: {"model": s.ErrosSchema}},
)
async def enviar_mensagem(
    loja_id: UUID, lead_id: UUID, corpo: s.MensagemVendedorIn, casos: Casos
) -> s.EnvioMensagemSchema:
    return s.EnvioMensagemSchema.de(await casos.enviar_mensagem(loja_id, lead_id, corpo.texto))


@router.get(
    "/leads/{lead_id}/rastro",
    response_model=sr.RastroLeadSchema,
    summary="Rastro dos turnos do agente neste lead",
    description=(
        "Cada turno com entradas (sem numero de cartao), mudancas no estado, ferramentas, "
        "chamadas ao LLM, texto final, eventos e custo estimado. Do mais antigo ao mais recente; "
        "`limite` pega os mais recentes. O rastro vence apos `RASTRO_DIAS` dias."
    ),
    responses={404: {"model": s.ErrosSchema}},
)
async def rastro_do_lead(
    loja_id: UUID,
    lead_id: UUID,
    casos: CasosRastro,
    limite: Annotated[int, Query(ge=1, le=200)] = LIMITE_PADRAO,
) -> sr.RastroLeadSchema:
    turnos = await casos.listar(loja_id, lead_id, limite)
    return sr.RastroLeadSchema(turnos=[sr.TurnoRastroSchema.de(t) for t in turnos])


@router.get(
    "/eventos",
    summary="Stream SSE de eventos da loja (EtapaMudou, MensagemNova, DonoMudou)",
    response_class=StreamingResponse,
    description=(
        "`text/event-stream`: cada `data:` e um JSON do schema `EventoPainel` "
        "(uniao discriminada por `evento`)."
    ),
)
async def eventos(
    loja_id: UUID,
    lojas: Annotated[RepositorioLojas, Depends(get_lojas_antes_do_stream, scope="function")],
    barramento: Annotated[BarramentoMensagens, Depends(get_barramento)],
) -> StreamingResponse:
    await _exigir_loja(lojas, loja_id)
    return StreamingResponse(
        eventos_sse(barramento.assinar(topico_painel(loja_id))),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
