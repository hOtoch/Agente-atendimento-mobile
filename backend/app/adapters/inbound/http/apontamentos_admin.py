"""Rotas do admin geral (equipe EquAItor): fila de erros apontados, decisão e regras (spec 033)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.inbound.http import schemas_apontamentos as s
from app.adapters.inbound.http.schemas_painel import ErrosSchema
from app.application.apontamentos import POR_PAGINA_PADRAO, CasosApontamentosAdmin
from app.application.auth.modelos import SessaoAtual
from app.application.regras_equipe import CasosRegrasEquipe
from app.domain.apontamentos import SituacaoApontamento
from app.infra.dependencias import (
    admin_autorizada,
    get_casos_apontamentos_admin,
    get_casos_regras_equipe,
    get_session,
)

router = APIRouter(
    prefix="/admin", tags=["apontamentos-admin"], dependencies=[Depends(admin_autorizada)]
)

Casos = Annotated[CasosApontamentosAdmin, Depends(get_casos_apontamentos_admin)]
CasosRegras = Annotated[CasosRegrasEquipe, Depends(get_casos_regras_equipe)]
Sessao = Annotated[AsyncSession, Depends(get_session)]
Atual = Annotated[SessaoAtual, Depends(admin_autorizada)]


@router.get("/apontamentos", response_model=s.PaginaFilaSchema)
async def fila(
    casos: Casos,
    loja_id: Annotated[UUID | None, Query(description="Só esta loja. Padrão: todas.")] = None,
    situacao: Annotated[SituacaoApontamento | None, Query()] = None,
    pagina: Annotated[int, Query(ge=1)] = 1,
) -> s.PaginaFilaSchema:
    """Fila da equipe, do mais antigo ao mais novo. Texto, correção e motivo anonimizados."""
    resultado = await casos.fila(
        loja_id=loja_id, situacao=situacao, pagina=pagina, por_pagina=POR_PAGINA_PADRAO
    )
    return s.fila_para_schema(resultado, pagina, POR_PAGINA_PADRAO)


@router.get("/apontamentos/pendentes", response_model=s.PendentesSchema)
async def pendentes(casos: Casos) -> s.PendentesSchema:
    """Quantos apontamentos esperam decisão (o contador do menu)."""
    return s.PendentesSchema(total=await casos.contar_pendentes())


@router.post(
    "/apontamentos/{apontamento_id}/decisao",
    response_model=s.DecisaoSchema,
    responses={
        404: {"model": ErrosSchema},
        409: {"model": ErrosSchema},
        422: {"model": ErrosSchema},
    },
)
async def decidir(
    apontamento_id: UUID, corpo: s.DecisaoIn, casos: Casos, atual: Atual, sessao: Sessao
) -> s.DecisaoSchema:
    """Decide um apontamento pendente (depois, trava: 409).

    Com `virou_regra` e `regra`, cria a regra da loja junto (limite de 30: 409; mais de 300
    caracteres: 422).
    """
    decisao = await casos.decidir(
        apontamento_id, corpo.situacao, corpo.nota, corpo.regra, atual.usuario_id
    )
    await sessao.commit()
    return s.decisao_para_schema(decisao)


@router.get(
    "/lojas/{id}/regras-equipe",
    response_model=list[s.RegraEquipeSchema],
    responses={404: {"model": ErrosSchema}},
)
async def listar_regras(id: UUID, casos: CasosRegras) -> list[s.RegraEquipeSchema]:
    return [s.regra_para_schema(r) for r in await casos.listar(id)]


@router.post(
    "/lojas/{id}/regras-equipe",
    status_code=201,
    response_model=s.RegraEquipeSchema,
    responses={
        404: {"model": ErrosSchema},
        409: {"model": ErrosSchema},
        422: {"model": ErrosSchema},
    },
)
async def criar_regra(
    id: UUID, corpo: s.RegraEquipeIn, casos: CasosRegras, atual: Atual, sessao: Sessao
) -> s.RegraEquipeSchema:
    """Cria uma regra da loja (até 300 caracteres; no máximo 30 por loja: 409)."""
    regra = await casos.criar(id, corpo.texto, atual.usuario_id)
    await sessao.commit()
    return s.regra_para_schema(regra)


@router.put(
    "/lojas/{id}/regras-equipe/{regra_id}",
    response_model=s.RegraEquipeSchema,
    responses={404: {"model": ErrosSchema}, 422: {"model": ErrosSchema}},
)
async def editar_regra(
    id: UUID, regra_id: UUID, corpo: s.RegraEquipeIn, casos: CasosRegras, sessao: Sessao
) -> s.RegraEquipeSchema:
    regra = await casos.editar(id, regra_id, corpo.texto)
    await sessao.commit()
    return s.regra_para_schema(regra)


@router.delete(
    "/lojas/{id}/regras-equipe/{regra_id}",
    status_code=204,
    responses={404: {"model": ErrosSchema}},
)
async def apagar_regra(id: UUID, regra_id: UUID, casos: CasosRegras, sessao: Sessao) -> Response:
    await casos.apagar(id, regra_id)
    await sessao.commit()
    return Response(status_code=204)
