"""Leitura SQL das lojas para a tela da equipe."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.models import Loja
from app.application.auth.modelos import LojaResumo


class LeitorLojasSql:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def listar(self) -> list[LojaResumo]:
        linhas = await self._s.execute(select(Loja.id, Loja.nome).order_by(Loja.nome, Loja.id))
        return [LojaResumo(id=i, nome=n) for i, n in linhas.all()]
