"""Rotas das fotos do estoque (painel): enviar, listar e remover, ate 3 por item."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.inbound.http.schemas_fotos import FotoSchema, FotosSchema
from app.adapters.outbound.db.fotos import RepositorioFotosSql
from app.application.fotos import GerenciarFotos
from app.application.midia import ArmazenamentoMidia
from app.domain.foto import Foto
from app.infra.dependencias import (
    get_armazenamento_midia,
    get_session,
    loja_autorizada_admin_altera,
)
from app.infra.settings import Settings, get_settings

router = APIRouter(tags=["estoque"], dependencies=[Depends(loja_autorizada_admin_altera)])


def get_gerenciar_fotos(
    session: Annotated[AsyncSession, Depends(get_session)],
    armazenamento: Annotated[ArmazenamentoMidia, Depends(get_armazenamento_midia)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> GerenciarFotos:
    return GerenciarFotos(
        RepositorioFotosSql(session),
        armazenamento,
        base_midia=settings.api_publica_url,
        limite_bytes=settings.midia_max_bytes,
    )


Casos = Annotated[GerenciarFotos, Depends(get_gerenciar_fotos)]
Sessao = Annotated[AsyncSession, Depends(get_session)]


def _out(f: Foto) -> FotoSchema:
    return FotoSchema(
        id=f.id, modelo=f.modelo, cor=f.cor, sku=f.sku, midia_url=f.midia_url, ordem=f.ordem
    )


@router.get("/lojas/{loja_id}/estoque/fotos", response_model=FotosSchema)
async def listar_fotos(loja_id: UUID, casos: Casos) -> FotosSchema:
    return FotosSchema(fotos=[_out(f) for f in await casos.listar(loja_id)])


@router.post(
    "/lojas/{loja_id}/estoque/fotos",
    status_code=201,
    response_model=FotoSchema,
    responses={
        413: {"description": "Arquivo acima do limite."},
        415: {"description": "Tipo de arquivo nao suportado (so JPEG, PNG ou WebP)."},
        422: {"description": "Campo invalido ou item com 3 fotos."},
    },
)
async def enviar_foto(
    loja_id: UUID,
    arquivo: Annotated[UploadFile, File()],
    modelo: Annotated[str, Form()],
    casos: Casos,
    sessao: Sessao,
    cor: Annotated[str | None, Form()] = None,
    sku: Annotated[str | None, Form()] = None,
) -> FotoSchema:
    # Le so ate o limite + 1 byte: um arquivo gigante nao vai inteiro para a memoria.
    dados = await arquivo.read(casos.limite_bytes + 1)
    foto = await casos.adicionar(
        loja_id,
        dados=dados,
        content_type=arquivo.content_type or "",
        modelo=modelo,
        cor=cor,
        sku=sku,
    )
    await sessao.commit()
    return _out(foto)


@router.delete(
    "/lojas/{loja_id}/estoque/fotos/{foto_id}",
    status_code=204,
    responses={404: {"description": "Foto nao encontrada."}},
)
async def remover_foto(loja_id: UUID, foto_id: UUID, casos: Casos, sessao: Sessao) -> Response:
    await casos.remover(loja_id, foto_id)
    await sessao.commit()
    return Response(status_code=204)
