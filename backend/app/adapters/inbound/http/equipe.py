"""Rotas da equipe (quem opera a plataforma): so usuarios marcados em `usuarios.equipe`."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.application.auth.portas import LeitorLojas
from app.infra.dependencias import equipe_autorizada, get_leitor_lojas

router = APIRouter(prefix="/equipe", tags=["equipe"], dependencies=[Depends(equipe_autorizada)])


class LojaEquipeSchema(BaseModel):
    id: UUID
    nome: str


@router.get("/lojas", response_model=list[LojaEquipeSchema])
async def listar_lojas(
    lojas: Annotated[LeitorLojas, Depends(get_leitor_lojas)],
) -> list[LojaEquipeSchema]:
    """Todas as lojas (id e nome): filtro da tela "Qualidade da IA"."""
    return [LojaEquipeSchema(id=loja.id, nome=loja.nome) for loja in await lojas.listar()]
