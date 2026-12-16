"""Rotas da loja para os erros que ela aponta na IA e para as regras da equipe (spec 033)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.inbound.http import schemas_apontamentos as s
from app.adapters.inbound.http.schemas_painel import ErrosSchema
from app.adapters.outbound.db.mensagens_apontaveis import LeitorMensagensApontaveisSql
from app.application.apontamentos import POR_PAGINA_PADRAO, CasosApontamentosLoja
from app.application.auth.modelos import SessaoAtual, Solicitante
from app.application.handoff import LeadNaoEncontrado
from app.application.painel.casos_de_uso import CasosPainel
from app.application.regras_equipe import CasosRegrasEquipe
from app.domain.acesso import Papel
from app.domain.apontamentos import SituacaoApontamento
from app.infra.dependencias import (
    get_casos_apontamentos_loja,
    get_casos_painel,
    get_casos_regras_equipe,
    get_session,
    loja_autorizada,
    loja_autorizada_equipe,
)

# So o POST (apontar erro) e o GET da lista (a Conversa do painel mostra o que ja foi apontado) sao
# da equipe: o vendedor tambem aponta e le, mas so das conversas que ele ve (`pode_ver_lead`; 404
# senao). Editar, retirar e as regras da equipe sao do gerente. Por isso a guarda vai em cada rota.
router = APIRouter(prefix="/lojas/{loja_id}", tags=["apontamentos"])

Casos = Annotated[CasosApontamentosLoja, Depends(get_casos_apontamentos_loja)]
CasosRegras = Annotated[CasosRegrasEquipe, Depends(get_casos_regras_equipe)]
Sessao = Annotated[AsyncSession, Depends(get_session)]
Atual = Annotated[SessaoAtual, Depends(loja_autorizada_equipe)]
CasosDoPainel = Annotated[CasosPainel, Depends(get_casos_painel)]


def get_leitor_leads(sessao: Sessao) -> LeitorMensagensApontaveisSql:
    return LeitorMensagensApontaveisSql(sessao)


LeitorLeads = Annotated[LeitorMensagensApontaveisSql, Depends(get_leitor_leads)]


def _vendedor(atual: SessaoAtual) -> Solicitante | None:
    """O recorte so vale para o login de vendedor; gerente e admin leem como sempre."""
    if atual.loja_id is None or atual.papel is not Papel.VENDEDOR:
        return None
    return Solicitante(
        papel=Papel.VENDEDOR,
        usuario_id=atual.usuario_id,
        vendedor_id=atual.vendedor_id,
        nome=None,
        admin=False,
    )


async def _exigir_lead_visivel(
    painel: CasosPainel, loja_id: UUID, lead_id: UUID | None, quem: Solicitante
) -> None:
    """404 se a conversa/mensagem nao existe ou o vendedor nao ve o lead (nao revela que existe)."""
    if lead_id is None:
        raise LeadNaoEncontrado(loja_id)
    await painel.exigir_visivel(loja_id, lead_id, quem)


@router.post(
    "/apontamentos",
    status_code=201,
    dependencies=[Depends(loja_autorizada_equipe)],
    response_model=s.ApontamentoSchema,
    responses={404: {"model": ErrosSchema}, 422: {"model": ErrosSchema}},
)
async def apontar(
    loja_id: UUID,
    corpo: s.ApontarIn,
    casos: Casos,
    atual: Atual,
    sessao: Sessao,
    painel: CasosDoPainel,
    leitor: LeitorLeads,
) -> s.ApontamentoSchema:
    """A loja aponta erro numa mensagem da IA, com a resposta certa. Nasce pendente.

    A mensagem precisa ser da loja e da IA (outra: 404 ou 422). A origem (conversa real ou
    simulador) sai da conversa. O autor é o usuário da sessão. O vendedor só aponta em
    conversa que ele vê (outra: 404).
    """
    quem = _vendedor(atual)
    if quem is not None:
        lead_id = await leitor.lead_da_mensagem(loja_id, corpo.mensagem_id)
        await _exigir_lead_visivel(painel, loja_id, lead_id, quem)
    apontamento = await casos.apontar(
        loja_id, atual.usuario_id, corpo.mensagem_id, corpo.correcao, corpo.motivo
    )
    await sessao.commit()
    return s.apontamento_para_schema(apontamento)


@router.get(
    "/apontamentos",
    dependencies=[Depends(loja_autorizada_equipe)],
    response_model=s.PaginaApontamentosSchema,
    responses={404: {"model": ErrosSchema}},
)
async def listar_apontamentos(
    loja_id: UUID,
    casos: Casos,
    atual: Atual,
    painel: CasosDoPainel,
    leitor: LeitorLeads,
    situacao: Annotated[SituacaoApontamento | None, Query()] = None,
    conversa_id: Annotated[UUID | None, Query()] = None,
    pagina: Annotated[int, Query(ge=1)] = 1,
) -> s.PaginaApontamentosSchema:
    """Os apontamentos da loja, do mais recente ao mais antigo, com a decisão e a nota.

    O vendedor só lê os de uma conversa que ele vê: `conversa_id` é obrigatório para ele e uma
    conversa de outro vendedor (ou sem `conversa_id`) dá 404.
    """
    quem = _vendedor(atual)
    if quem is not None:
        lead_id = (
            None if conversa_id is None else await leitor.lead_da_conversa(loja_id, conversa_id)
        )
        await _exigir_lead_visivel(painel, loja_id, lead_id, quem)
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
