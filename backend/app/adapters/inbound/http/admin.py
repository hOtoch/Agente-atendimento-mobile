"""Rotas do admin geral (login sem loja, `usuarios.admin`): lista das lojas da plataforma."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.application.cadastro_erp import AlertasCadastro
from app.application.onboarding.portas import SituacaoLojas
from app.application.perfil_atendimento.casos_de_uso import CasosPerfilEquipe
from app.domain.onboarding import SituacaoAgente
from app.infra.dependencias import (
    admin_autorizada,
    get_alertas_cadastro,
    get_casos_perfil_equipe,
    get_situacao_lojas,
)

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(admin_autorizada)])


class LojaAdminSchema(BaseModel):
    id: UUID
    nome: str
    email_dono: str | None
    situacao: SituacaoAgente
    enviado_em: datetime | None
    perfil_em_uso: int | None
    """Numero da versao do perfil de atendimento em uso (None = vale o padrao da Power)."""
    ia_pausada: bool
    erp_atencao: bool
    """O cadastro do ERP da loja tem algum alerta (nada importado, queda, pendentes antigos)."""


@router.get("/lojas", response_model=list[LojaAdminSchema])
async def listar_lojas(
    lojas: Annotated[SituacaoLojas, Depends(get_situacao_lojas)],
    perfis: Annotated[CasosPerfilEquipe, Depends(get_casos_perfil_equipe)],
    cadastro: Annotated[AlertasCadastro, Depends(get_alertas_cadastro)],
) -> list[LojaAdminSchema]:
    """Todas as lojas por nome, com a situação do agente, o perfil em uso e o alerta do ERP."""
    em_uso = {loja_id: versao.numero for loja_id, versao in await perfis.listar_em_uso()}
    resumos = await lojas.listar()
    atencao = await cadastro.das_lojas([r.loja_id for r in resumos])
    return [
        LojaAdminSchema(
            id=r.loja_id,
            nome=r.nome,
            email_dono=r.email_dono,
            situacao=r.situacao,
            enviado_em=r.enviado_em,
            perfil_em_uso=em_uso.get(r.loja_id),
            ia_pausada=r.ia_pausada,
            erp_atencao=atencao.get(r.loja_id, False),
        )
        for r in resumos
    ]
