"""Rotas do painel do vendedor: kanban, detalhe, movimentos, handoff, mensagens e SSE."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.inbound.http import schemas_painel as s
from app.adapters.inbound.http import schemas_rastro as sr
from app.adapters.inbound.http.sse import SSE_HEADERS, eventos_sse
from app.adapters.outbound.barramento.painel import topico_painel
from app.adapters.outbound.db.painel import RepositorioPainelSql
from app.adapters.outbound.db.rastro import LeitorRastroSql
from app.application.auth.modelos import SessaoAtual, Solicitante
from app.application.canal import BarramentoMensagens
from app.application.config.modelos import LojaNaoEncontrada
from app.application.config.portas import RepositorioLojas
from app.application.painel.casos_de_uso import CasosPainel
from app.application.painel.filtro_eventos import (
    FiltroEventosPainel,
    LeadDoEvento,
    filtrar_eventos,
)
from app.application.painel.rastro import LIMITE_PADRAO, ConsultarRastro
from app.domain.acesso import Papel
from app.infra.dependencias import (
    get_abrir_sessao,
    get_barramento,
    get_casos_painel,
    get_lojas,
    get_lojas_antes_do_stream,
    get_session,
    loja_autorizada,
    loja_autorizada_equipe,
    loja_autorizada_equipe_admin_altera,
)

router = APIRouter(
    prefix="/lojas/{loja_id}", tags=["painel"], dependencies=[Depends(loja_autorizada_equipe)]
)

# Marcar a conversa como vista: equipe da loja, e o admin geral passa (a rota nao grava para ele).
# Router a parte porque a guarda do router principal recusa toda escrita do admin.
router_visto = APIRouter(
    prefix="/lojas/{loja_id}",
    tags=["painel"],
    dependencies=[Depends(loja_autorizada_equipe_admin_altera)],
)

Casos = Annotated[CasosPainel, Depends(get_casos_painel)]
Lojas = Annotated[RepositorioLojas, Depends(get_lojas)]


def _solicitante_de(atual: SessaoAtual | None) -> Solicitante | None:
    if atual is None:
        return None
    return Solicitante(
        papel=atual.papel or Papel.GERENTE,
        usuario_id=atual.usuario_id,
        vendedor_id=atual.vendedor_id,
        nome=None,
        admin=atual.loja_id is None,
    )


def get_solicitante(
    atual: Annotated[SessaoAtual | None, Depends(loja_autorizada_equipe)],
) -> Solicitante | None:
    """Quem pede, a partir da sessao ja autorizada pelo router (a mesma dependencia, em cache).

    Sessao sem loja e o admin geral (ve tudo, so leitura: a guarda ja barra a escrita). Sessao de
    loja sem papel (antiga) vale como gerente. `None` so ocorre quando a autorizacao e liberada
    por override nos testes: sem solicitante, sem recorte.
    """
    return _solicitante_de(atual)


def get_solicitante_visto(
    atual: Annotated[SessaoAtual | None, Depends(loja_autorizada_equipe_admin_altera)],
) -> Solicitante | None:
    """Como `get_solicitante`, para a rota do router que o admin geral tambem escreve."""
    return _solicitante_de(atual)


Quem = Annotated[Solicitante | None, Depends(get_solicitante)]
QuemVisto = Annotated[Solicitante | None, Depends(get_solicitante_visto)]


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
async def listar_leads(loja_id: UUID, casos: Casos, lojas: Lojas, quem: Quem) -> s.KanbanSchema:
    await _exigir_loja(lojas, loja_id)
    return s.KanbanSchema.de(await casos.kanban(loja_id, solicitante=quem))


@router.get(
    "/leads/pendencias",
    response_model=s.PendenciasSchema,
    summary='Conversas que "precisam de voce" (menu e aba do navegador)',
    description=(
        "As conversas com pendencia humana para o login: Nova (atribuida a ele e nunca aberta), "
        "mensagens do cliente nao vistas e aguardando vendedor sem ninguem definido. O admin "
        "geral recebe a lista vazia. Da mais recente para a mais antiga."
    ),
    responses={404: {"model": s.ErrosSchema}},
)
async def pendencias(loja_id: UUID, casos: Casos, lojas: Lojas, quem: Quem) -> s.PendenciasSchema:
    await _exigir_loja(lojas, loja_id)
    return s.PendenciasSchema.de(await casos.pendencias(loja_id, solicitante=quem))


@router.get(
    "/leads/{lead_id}",
    response_model=s.DetalheLeadSchema,
    summary="Detalhe do lead",
    responses={404: {"model": s.ErrosSchema}},
)
async def detalhe_lead(
    loja_id: UUID, lead_id: UUID, casos: Casos, quem: Quem
) -> s.DetalheLeadSchema:
    return s.DetalheLeadSchema.de(await casos.detalhe(loja_id, lead_id, solicitante=quem))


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
    loja_id: UUID, lead_id: UUID, corpo: s.MoverEtapaIn, casos: Casos, quem: Quem
) -> s.CardLeadSchema:
    return s.CardLeadSchema.de(
        await casos.mover_etapa(loja_id, lead_id, corpo.etapa, solicitante=quem)
    )


@router.post(
    "/leads/{lead_id}/assumir",
    response_model=s.CardLeadSchema,
    summary="Vendedor assume a conversa (a IA fica em silencio)",
    responses={404: {"model": s.ErrosSchema}, 409: {"model": s.ErrosSchema}},
)
async def assumir(
    loja_id: UUID, lead_id: UUID, corpo: s.AssumirIn, casos: Casos, quem: Quem
) -> s.CardLeadSchema:
    # o `vendedor_id` do corpo so vale sem sessao de loja; no painel, quem assume e o proprio login
    return s.CardLeadSchema.de(
        await casos.assumir(loja_id, lead_id, corpo.vendedor_id, solicitante=quem)
    )


@router.post(
    "/leads/{lead_id}/devolver",
    response_model=s.CardLeadSchema,
    summary="Devolve a conversa para a IA",
    responses={404: {"model": s.ErrosSchema}, 409: {"model": s.ErrosSchema}},
)
async def devolver(loja_id: UUID, lead_id: UUID, casos: Casos, quem: Quem) -> s.CardLeadSchema:
    return s.CardLeadSchema.de(await casos.devolver(loja_id, lead_id, solicitante=quem))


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
async def resetar(loja_id: UUID, lead_id: UUID, casos: Casos, quem: Quem) -> Response:
    await casos.resetar(loja_id, lead_id, solicitante=quem)
    return Response(status_code=204)


@router.post(
    "/leads/{lead_id}/mensagens",
    status_code=201,
    response_model=s.EnvioMensagemSchema,
    summary="Envia uma mensagem como vendedor (exige ter assumido a conversa)",
    responses={404: {"model": s.ErrosSchema}, 409: {"model": s.ErrosSchema}},
)
async def enviar_mensagem(
    loja_id: UUID, lead_id: UUID, corpo: s.MensagemVendedorIn, casos: Casos, quem: Quem
) -> s.EnvioMensagemSchema:
    return s.EnvioMensagemSchema.de(
        await casos.enviar_mensagem(loja_id, lead_id, corpo.texto, solicitante=quem)
    )


@router_visto.post(
    "/leads/{lead_id}/visto",
    status_code=204,
    summary="Marca a conversa como vista por quem esta logado",
    description=(
        "O visto e por login (abrir no celular vale no computador). O admin geral recebe 204 "
        'sem gravar: abrir a conversa da Ana "vendo como loja" nao a tira do Nova dela. '
        "Conversa que o vendedor nao ve: 404."
    ),
    responses={404: {"model": s.ErrosSchema}},
)
async def marcar_visto(loja_id: UUID, lead_id: UUID, casos: Casos, quem: QuemVisto) -> Response:
    await casos.marcar_visto(loja_id, lead_id, solicitante=quem)
    return Response(status_code=204)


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
    painel: Casos,
    quem: Quem,
    limite: Annotated[int, Query(ge=1, le=200)] = LIMITE_PADRAO,
) -> sr.RastroLeadSchema:
    await painel.exigir_visivel(loja_id, lead_id, quem)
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
    quem: Quem,
    abrir_sessao: Annotated[
        Callable[[], AbstractAsyncContextManager[AsyncSession]], Depends(get_abrir_sessao)
    ],
) -> StreamingResponse:
    await _exigir_loja(lojas, loja_id)
    origem = barramento.assinar(topico_painel(loja_id))

    # todo papel passa pelo filtro: ninguem recebe a conversa do Simulador, e o vendedor so o que ve
    # (cada consulta abre uma sessao curta: a conexao nao fica presa enquanto o stream esta aberto)
    async def consulta(lead_id: UUID) -> LeadDoEvento | None:
        async with abrir_sessao() as sessao:
            return await RepositorioPainelSql(sessao).dono_do_lead(loja_id, lead_id)

    origem = filtrar_eventos(
        origem,
        FiltroEventosPainel(
            papel=None if quem is None or quem.admin else quem.papel,
            vendedor_id=None if quem is None else quem.vendedor_id,
            consulta=consulta,
        ),
    )
    return StreamingResponse(
        eventos_sse(origem),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
