"""Leitor das regras da equipe para o turno (spec 033): sessao curta por chamada.

Implementa `LeitorRegrasEquipe` (porta do agente). Abre a propria sessao, como o leitor do perfil
de atendimento: uma falha de leitura aqui nao suja a transacao do turno.
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.regras_equipe import RepositorioRegrasEquipeSql


class LeitorRegrasEquipePorFabrica:
    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = factory

    async def textos(self, loja_id: UUID) -> Sequence[str]:
        async with self._factory() as session:
            return [r.texto for r in await RepositorioRegrasEquipeSql(session).listar(loja_id)]
