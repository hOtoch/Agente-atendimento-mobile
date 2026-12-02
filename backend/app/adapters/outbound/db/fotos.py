"""Repositorios Postgres das fotos do estoque (#127).

`RepositorioFotosSql` trabalha na sessao da requisicao (as rotas do painel; quem chama faz o
commit). `RepositorioFotosSqlIsolado` abre a PROPRIA sessao a cada chamada: e o que o agente usa
na ferramenta `enviar_foto`, que nunca divide transacao com o turno.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.models import FotoEstoqueRow
from app.domain.foto import Foto


def _foto(linha: FotoEstoqueRow) -> Foto:
    return Foto(
        id=linha.id,
        modelo=linha.modelo,
        cor=linha.cor,
        sku=linha.sku,
        midia_url=linha.midia_url,
        ordem=linha.ordem,
    )


class RepositorioFotosSql:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def listar(self, loja_id: UUID) -> list[Foto]:
        linhas = await self._session.execute(
            select(FotoEstoqueRow)
            .where(FotoEstoqueRow.loja_id == loja_id)
            .order_by(
                FotoEstoqueRow.modelo,
                FotoEstoqueRow.cor.asc().nulls_first(),
                FotoEstoqueRow.sku.asc().nulls_first(),
                FotoEstoqueRow.ordem,
                FotoEstoqueRow.criado_em,
            )
        )
        return [_foto(linha) for linha in linhas.scalars()]

    async def adicionar(
        self,
        loja_id: UUID,
        *,
        modelo: str,
        cor: str | None,
        sku: str | None,
        midia_url: str,
        ordem: int,
    ) -> Foto:
        linha = FotoEstoqueRow(
            loja_id=loja_id, modelo=modelo, cor=cor, sku=sku, midia_url=midia_url, ordem=ordem
        )
        self._session.add(linha)
        await self._session.flush()
        return _foto(linha)

    async def remover(self, loja_id: UUID, foto_id: UUID) -> bool:
        resultado = await self._session.execute(
            delete(FotoEstoqueRow)
            .where(FotoEstoqueRow.id == foto_id, FotoEstoqueRow.loja_id == loja_id)
            .returning(FotoEstoqueRow.id)
        )
        return resultado.scalar_one_or_none() is not None


class RepositorioFotosSqlIsolado:
    """A mesma porta, com uma sessao propria (e commit) por chamada."""

    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = factory

    async def listar(self, loja_id: UUID) -> list[Foto]:
        async with self._factory() as session:
            return await RepositorioFotosSql(session).listar(loja_id)

    async def adicionar(
        self,
        loja_id: UUID,
        *,
        modelo: str,
        cor: str | None,
        sku: str | None,
        midia_url: str,
        ordem: int,
    ) -> Foto:
        async with self._factory() as session:
            foto = await RepositorioFotosSql(session).adicionar(
                loja_id, modelo=modelo, cor=cor, sku=sku, midia_url=midia_url, ordem=ordem
            )
            await session.commit()
            return foto

    async def remover(self, loja_id: UUID, foto_id: UUID) -> bool:
        async with self._factory() as session:
            removida = await RepositorioFotosSql(session).remover(loja_id, foto_id)
            await session.commit()
            return removida
