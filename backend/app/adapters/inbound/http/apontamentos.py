"""Rotas da loja para os erros que ela aponta na IA e para as regras da equipe (spec 033)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.inbound.http import schemas_apontamentos as s
from app.adapters.inbound.http.schemas_painel import ErrosSchema
from app.application.apontamentos import POR_PAGINA_PADRAO, CasosApontamentosLoja
from app.application.auth.modelos import SessaoAtual
from app.application.regras_equipe import CasosRegrasEquipe
from app.domain.apontamentos import SituacaoApontamento
from app.infra.dependencias import (
    get_casos_apontamentos_loja,
    get_casos_regras_equipe,
    get_session,
    loja_autorizada,
    loja_autorizada_equipe,
)

# So o POST (apontar erro) e da equipe: o vendedor tambem aponta. Listar, editar e retirar os
# apontamentos da loja e das regras da equipe e do gerente. Por isso a guarda vai em cada rota.
router = APIRouter(prefix="/lojas/{loja_id}", tags=["apontamentos"])

Casos = Annotated[CasosApontamentosLoja, Depends(get_casos_apontamentos_loja)]
CasosRegras = Annotated[CasosRegrasEquipe, Depends(get_casos_regras_equipe)]
Sessao = Annotated[AsyncSession, Depends(get_session)]
Atual = Annotated[SessaoAtual, Depends(loja_autorizada_equipe)]


@router.post(
    "/apontamentos",
    status_code=201,
    dependencies=[Depends(loja_autorizada_equipe)],
    response_model=s.ApontamentoSchema,
    responses={404: {"model": ErrosSchema}, 422: {"model": ErrosSchema}},
)
async def apontar(
    loja_id: UUID, corpo: s.ApontarIn, casos: Casos, atual: Atual, sessao: Sessao
) -> s.ApontamentoSchema:
    """A loja aponta erro numa mensagem da IA, com a resposta certa. Nasce pendente.

    A mensagem precisa ser da loja e da IA (outra: 404 ou 422). A origem (conversa real ou
    simulador) sai da conversa. O autor é o usuário da sessão.
    """
    apontamento = await casos.apontar(
        loja_id, atual.usuario_id, corpo.mensagem_id, corpo.correcao, corpo.motivo
    )
    await sessao.commit()
    return s.apontamento_para_schema(apontamento)


@router.get(
    "/apontamentos",
    dependencies=[Depends(loja_autorizada)],
    response_model=s.PaginaApontamentosSchema,
)
async def listar_apontamentos(
    loja_id: UUID,
    casos: Casos,
    situacao: Annotated[SituacaoApontamento | None, Query()] = None,
    conversa_id: Annotated[UUID | None, Query()] = None,
    pagina: Annotated[int, Query(ge=1)] = 1,
) -> s.PaginaApontamentosSchema:
    """Os apontamentos da loja, do mais recente ao mais antigo, com a decisão e a nota."""
    resultado = await casos.listar(
        loja_id,
        situacao=situacao,
        conversa_id=conversa_id,
        pagina=pagina,
        por_pagina=POR_PAGINA_PADRAO,
    )
    return s.pagina_para_schema(resultado, pagina, POR_PAGINA_PADRAO)


@router.patch(
    "/apontamentos/{apontamento_id}",
    dependencies=[Depends(loja_autorizada)],
    response_model=s.ApontamentoSchema,
    responses={
        404: {"model": ErrosSchema},
        409: {"model": ErrosSchema},
        422: {"model": ErrosSchema},
    },
)
async def editar_apontamento(
    loja_id: UUID,
    apontamento_id: UUID,
    corpo: s.EditarApontamentoIn,
    casos: Casos,
    sessao: Sessao,
) -> s.ApontamentoSchema:
    """Troca a correção e o motivo. Só enquanto pendente (decidido: 409)."""
    editado = await casos.editar(loja_id, apontamento_id, corpo.correcao, corpo.motivo)
    await sessao.commit()
    return s.apontamento_para_schema(editado)


@router.delete(
    "/apontamentos/{apontamento_id}",
    status_code=204,
    dependencies=[Depends(loja_autorizada)],
    responses={404: {"model": ErrosSchema}, 409: {"model": ErrosSchema}},
)
async def retirar_apontamento(
    loja_id: UUID, apontamento_id: UUID, casos: Casos, sessao: Sessao
) -> Response:
    """Retira o apontamento. Só enquanto pendente (decidido: 409)."""
    await casos.retirar(loja_id, apontamento_id)
    await sessao.commit()
    return Response(status_code=204)


@router.get(
    "/regras-equipe",
    dependencies=[Depends(loja_autorizada)],
    response_model=list[s.RegraEquipeSchema],
)
async def ler_regras_equipe(loja_id: UUID, casos: CasosRegras) -> list[s.RegraEquipeSchema]:
    """As regras da equipe para esta loja, só para leitura (quem edita é o admin)."""
    return [s.regra_para_schema(r) for r in await casos.listar_para_a_loja(loja_id)]
