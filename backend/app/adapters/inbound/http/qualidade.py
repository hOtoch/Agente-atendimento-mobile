"""Rotas da equipe para a qualidade da IA nas conversas reais (spec 013, T4)."""

from __future__ import annotations

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.inbound.http import schemas_qualidade as s
from app.adapters.inbound.http.schemas_painel import ErrosSchema
from app.application.auth.modelos import SessaoAtual
from app.application.qualidade.consultar import POR_PAGINA, ConsultarQualidade, MarcarNaoEErro
from app.domain.qualidade.modelos import Metrica
from app.infra.dependencias import (
    equipe_autorizada,
    get_consultar_qualidade,
    get_marcar_nao_e_erro,
    get_session,
)

router = APIRouter(
    prefix="/equipe/qualidade", tags=["qualidade"], dependencies=[Depends(equipe_autorizada)]
)

Consulta = Annotated[ConsultarQualidade, Depends(get_consultar_qualidade)]
Marcacao = Annotated[MarcarNaoEErro, Depends(get_marcar_nao_e_erro)]
De = Annotated[
    date | None,
    Query(description="Primeiro dia (AAAA-MM-DD, America/Sao_Paulo). Padrão: 30 dias até `ate`."),
]
Ate = Annotated[date | None, Query(description="Último dia, inclusive. Padrão: hoje.")]
Loja = Annotated[UUID | None, Query(description="Só esta loja. Padrão: todas.")]


@router.get("/resumo", response_model=s.ResumoQualidadeSchema)
async def resumo(
    casos: Consulta, de: De = None, ate: Ate = None, loja_id: Loja = None
) -> s.ResumoQualidadeSchema:
    """% das 4 métricas no período, com a variação contra o período anterior de mesmo tamanho."""
    return s.resumo_para_schema(await casos.resumo(de, ate, loja_id))


@router.get("/serie", response_model=list[s.PontoDiaSchema])
async def serie(
    casos: Consulta, de: De = None, ate: Ate = None, loja_id: Loja = None
) -> list[s.PontoDiaSchema]:
    """Um ponto por dia do período; dia ainda não analisado vem com `sem_analise=true`."""
    return [s.ponto_para_schema(p) for p in await casos.serie(de, ate, loja_id)]


@router.get("/violacoes", response_model=s.PaginaViolacoesSchema)
async def listar_violacoes(
    casos: Consulta,
    de: De = None,
    ate: Ate = None,
    loja_id: Loja = None,
    metrica: Annotated[Metrica | None, Query()] = None,
    pagina: Annotated[int, Query(ge=1)] = 1,
) -> s.PaginaViolacoesSchema:
    """Violações do período, mais recentes primeiro, 50 por página (inclui as "não é erro")."""
    resultado = await casos.violacoes(de, ate, loja_id, metrica, pagina)
    return s.pagina_para_schema(resultado, pagina, POR_PAGINA)


@router.get(
    "/violacoes/{violacao_id}",
    response_model=s.DetalheViolacaoSchema,
    responses={404: {"model": ErrosSchema}},
)
async def detalhe_violacao(violacao_id: UUID, casos: Consulta) -> s.DetalheViolacaoSchema:
    """Uma violação com o trecho anonimizado."""
    return s.detalhe_para_schema(await casos.violacao(violacao_id))


@router.put(
    "/violacoes/{violacao_id}/nao-e-erro",
    status_code=204,
    responses={404: {"model": ErrosSchema}},
)
async def marcar_nao_e_erro(
    violacao_id: UUID,
    casos: Marcacao,
    atual: Annotated[SessaoAtual, Depends(equipe_autorizada)],
    sessao: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    """A equipe diz que não é erro: sai da conta dos percentuais. Marcar de novo é aceito."""
    await casos.marcar(violacao_id, atual.usuario_id)
    await sessao.commit()
    return Response(status_code=204)


@router.delete(
    "/violacoes/{violacao_id}/nao-e-erro",
    status_code=204,
    responses={404: {"model": ErrosSchema}},
)
async def desfazer_nao_e_erro(
    violacao_id: UUID,
    casos: Marcacao,
    sessao: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    """Desfaz a marcação "não é erro": a violação volta para a conta."""
    await casos.desfazer(violacao_id)
    await sessao.commit()
    return Response(status_code=204)
