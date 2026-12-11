"""Repositorio Postgres da chave do Mercado Phone por loja (spec 025). So `flush`; sem commit."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.models import CredencialErpRow
from app.application.config.credencial_erp import CofreSegredos, EstadoCredencial
from app.domain.credencial_erp import CredencialMercadoPhone, TipoCredencial


class RepositorioCredencialErpSql:
    def __init__(self, session: AsyncSession, cofre: CofreSegredos) -> None:
        self._s = session
        self._cofre = cofre

    async def obter(self, loja_id: UUID) -> CredencialMercadoPhone | None:
        row = await self._s.get(CredencialErpRow, loja_id, populate_existing=True)
        if row is None:
            return None
        valor = self._cofre.decifrar(bytes(row.valor_cifrado))
        return CredencialMercadoPhone(TipoCredencial(row.tipo), valor)

    async def estado(self, loja_id: UUID) -> EstadoCredencial:
        linha = (
            await self._s.execute(
                select(CredencialErpRow.tipo, CredencialErpRow.atualizada_em).where(
                    CredencialErpRow.loja_id == loja_id
                )
            )
        ).one_or_none()
        if linha is None:
            return EstadoCredencial(configurada=False, tipo=None, atualizada_em=None)
        return EstadoCredencial(
            configurada=True, tipo=TipoCredencial(linha.tipo), atualizada_em=linha.atualizada_em
        )

    async def salvar(self, loja_id: UUID, credencial: CredencialMercadoPhone) -> None:
        # cifra antes de tocar no banco: sem chave mestra nada e gravado
        valores = {
            "tipo": credencial.tipo.value,
            "valor_cifrado": self._cofre.cifrar(credencial.valor),
            "atualizada_em": datetime.now(UTC),
        }
        stmt = insert(CredencialErpRow).values(loja_id=loja_id, **valores)
        await self._s.execute(
            stmt.on_conflict_do_update(index_elements=[CredencialErpRow.loja_id], set_=valores)
        )

    async def remover(self, loja_id: UUID) -> None:
        await self._s.execute(delete(CredencialErpRow).where(CredencialErpRow.loja_id == loja_id))
