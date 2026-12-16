"""Gestao de acessos da loja (spec 046): o gerente (ou o admin geral) da e tira o login."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.inbound.http import schemas_acessos as s
from app.application.auth.acessos import CasosAcessos
from app.application.auth.modelos import Acesso
from app.infra.dependencias import get_casos_acessos, get_session, loja_autorizada_admin_altera

router = APIRouter(
    prefix="/lojas/{loja_id}/acessos",
    tags=["acessos"],
    dependencies=[Depends(loja_autorizada_admin_altera)],
)

Casos = Annotated[CasosAcessos, Depends(get_casos_acessos)]
Sessao = Annotated[AsyncSession, Depends(get_session)]


def _acesso_out(a: Acesso) -> s.AcessoSchema:
    return s.AcessoSchema(
        usuario_id=a.usuario_id,
        email=a.email,
        papel=a.papel,
        nome=a.nome,
        vendedor_id=a.vendedor_id,
        vendedor_nome=a.vendedor_nome,
        ativo=a.ativo,
        ultimo_login_em=a.ultimo_login_em,
    )


@router.get("", response_model=s.AcessosSchema)
async def listar_acessos(loja_id: UUID, casos: Casos) -> s.AcessosSchema:
    """Logins da loja (gerentes e vendedores, ativos ou não), em ordem de e-mail."""
    return s.AcessosSchema(acessos=[_acesso_out(a) for a in await casos.listar(loja_id)])


@router.post("", response_model=s.AcessoCriadoSchema, status_code=201)
async def dar_acesso(
    loja_id: UUID, corpo: s.DarAcessoIn, casos: Casos, sessao: Sessao
) -> s.AcessoCriadoSchema:
    """Cria o login com senha provisória (mostrada só aqui). E-mail de login inativo da mesma
    loja reativa o login; de outra loja ou já ativo, 409."""
    criado = await casos.dar_acesso(
        loja_id,
        email=corpo.email,
        papel=corpo.papel,
        vendedor_id=corpo.vendedor_id,
        nome=corpo.nome,
    )
    await sessao.commit()
    return s.AcessoCriadoSchema(
        acesso=_acesso_out(criado.acesso), senha_provisoria=criado.senha_provisoria
    )


@router.post("/{usuario_id}/senha", response_model=s.SenhaProvisoriaSchema)
async def redefinir_senha(
    loja_id: UUID, usuario_id: UUID, casos: Casos, sessao: Sessao
) -> s.SenhaProvisoriaSchema:
    """Nova senha provisória (mostrada só aqui); derruba as sessões do login."""
    senha = await casos.redefinir_senha(loja_id, usuario_id)
    await sessao.commit()
    return s.SenhaProvisoriaSchema(senha_provisoria=senha)


@router.delete("/{usuario_id}", status_code=204)
async def tirar_acesso(loja_id: UUID, usuario_id: UUID, casos: Casos, sessao: Sessao) -> Response:
    """Desativa o login e derruba as sessões. O último gerente ativo não sai (409)."""
    await casos.tirar_acesso(loja_id, usuario_id)
    await sessao.commit()
    return Response(status_code=204)
