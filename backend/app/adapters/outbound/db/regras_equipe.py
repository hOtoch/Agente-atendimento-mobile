"""Repositorio SQL das regras da equipe (porta em `application/regras_equipe`, spec 033).

So `flush`/`execute`: quem comita e o chamador.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.models import Loja, RegraEquipeRow
from app.application.regras_equipe import RegraEquipe


def _regra(row: RegraEquipeRow) -> RegraEquipe:
    return RegraEquipe(
        id=row.id,
        loja_id=row.loja_id,
        texto=row.texto,
        apontamento_id=row.apontamento_id,
        criado_por=row.criado_por,
        criado_em=row.criado_em,
        atualizado_em=row.atualizado_em,
    )


class RepositorioRegrasEquipeSql:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def travar_loja(self, loja_id: UUID) -> None:
        # Mesma trava do perfil de atendimento: duas criacoes juntas nao passam do limite.
        await self._s.execute(select(Loja.id).where(Loja.id == loja_id).with_for_update())

    async def listar(self, loja_id: UUID) -> list[RegraEquipe]:
        rows = await self._s.scalars(
            select(RegraEquipeRow)
            .where(RegraEquipeRow.loja_id == loja_id)
            .order_by(RegraEquipeRow.criado_em, RegraEquipeRow.id)
            .execution_options(populate_existing=True)
        )
        return [_regra(r) for r in rows]

    async def contar(self, loja_id: UUID) -> int:
        total = await self._s.scalar(
            select(func.count())
            .select_from(RegraEquipeRow)
            .where(RegraEquipeRow.loja_id == loja_id)
        )
        return int(total or 0)

    async def criar(
        self,
        loja_id: UUID,
        texto: str,
        *,
        apontamento_id: UUID | None = None,
        criado_por: UUID | None = None,
    ) -> RegraEquipe:
        # `clock_timestamp()` (e nao o `now()` da transacao): regras criadas na mesma transacao
        # ficam na ordem de criacao, que e a ordem em que entram no prompt.
        row = RegraEquipeRow(
            loja_id=loja_id,
            texto=texto,
            apontamento_id=apontamento_id,
            criado_por=criado_por,
            criado_em=func.clock_timestamp(),
            atualizado_em=func.clock_timestamp(),
        )
        self._s.add(row)
        await self._s.flush()
        await self._s.refresh(row)
        return _regra(row)

    async def editar(self, loja_id: UUID, regra_id: UUID, texto: str) -> RegraEquipe | None:
        row = await self._s.scalar(
            update(RegraEquipeRow)
            .where(RegraEquipeRow.id == regra_id, RegraEquipeRow.loja_id == loja_id)
            .values(texto=texto, atualizado_em=func.clock_timestamp())
            .returning(RegraEquipeRow)
            .execution_options(populate_existing=True)
        )
        return None if row is None else _regra(row)

    async def apagar(self, loja_id: UUID, regra_id: UUID) -> bool:
        resultado = await self._s.execute(
            delete(RegraEquipeRow).where(
                RegraEquipeRow.id == regra_id, RegraEquipeRow.loja_id == loja_id
            )
        )
        return bool(resultado.rowcount)  # type: ignore[attr-defined]
