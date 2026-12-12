"""LeitorRegrasEquipePorFabrica contra Postgres real (spec 033, SCRUM-196): a leitura do turno
abre sessao propria, devolve so os textos da loja e enxerga a regra nova na proxima chamada."""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.config import RepositorioLojasSql
from app.adapters.outbound.db.leitor_regras_equipe import LeitorRegrasEquipePorFabrica
from app.adapters.outbound.db.regras_equipe import RepositorioRegrasEquipeSql

pytestmark = pytest.mark.integration


async def test_le_so_as_regras_da_loja_a_cada_chamada(session: AsyncSession) -> None:
    repo_lojas = RepositorioLojasSql(session)
    a = await repo_lojas.criar("A")
    b = await repo_lojas.criar("B")
    repo = RepositorioRegrasEquipeSql(session)
    await repo.criar(a, "Primeira da A.")
    await repo.criar(a, "Segunda da A.")
    await session.commit()
    leitor = LeitorRegrasEquipePorFabrica(async_sessionmaker(session.bind, expire_on_commit=False))

    assert list(await leitor.textos(a)) == ["Primeira da A.", "Segunda da A."]
    assert list(await leitor.textos(b)) == []

    regra = await repo.criar(b, "Só da B.")
    await session.commit()
    assert list(await leitor.textos(b)) == ["Só da B."]
    assert list(await leitor.textos(a)) == ["Primeira da A.", "Segunda da A."]

    await repo.apagar(b, regra.id)
    await session.commit()
    assert list(await leitor.textos(b)) == []
