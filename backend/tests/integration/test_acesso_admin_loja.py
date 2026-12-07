"""Admin geral nas rotas de loja com o app real e o banco de teste (sessao do banco de verdade)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.auth.usuarios import RepositorioUsuariosSql
from app.adapters.outbound.db.config import RepositorioLojasSql
from app.application.auth.memoria import MemoriaSessoes
from app.infra.dependencias import get_session, get_sessoes
from app.main import app
from tests.integration.conftest import aplicar_migrations

pytestmark = [pytest.mark.integration, pytest.mark.autenticacao_real]

Ambiente = tuple[httpx.AsyncClient, async_sessionmaker[AsyncSession], MemoriaSessoes, UUID]


@pytest.fixture
async def ambiente(db_url: str) -> AsyncIterator[Ambiente]:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        loja = await RepositorioLojasSql(s).criar("Loja A")
        await s.commit()
    sessoes = MemoriaSessoes()

    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = _sessao
    app.dependency_overrides[get_sessoes] = lambda: sessoes
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c, factory, sessoes, loja
    app.dependency_overrides.clear()
    await engine.dispose()


async def _logar_admin(ambiente: Ambiente, *, ativo: bool = True) -> None:
    c, factory, sessoes, _ = ambiente
    async with factory() as s:
        repo = RepositorioUsuariosSql(s)
        admin = await repo.criar_admin("adm@x.com", "h")
        if not ativo:
            await repo.definir_ativo(admin.id, False)
        await s.commit()
    c.cookies.set("sessao", await sessoes.criar(admin.id, None))


async def test_admin_ativo_le_e_altera_o_liberado_e_nao_responde_cliente(
    ambiente: Ambiente,
) -> None:
    c, _, _, loja = ambiente
    await _logar_admin(ambiente)
    assert (await c.get(f"/lojas/{loja}/config/preco")).status_code == 200
    assert (await c.get(f"/lojas/{loja}/leads")).status_code == 200
    r = await c.post(f"/lojas/{loja}/leads/{uuid4()}/assumir")
    assert r.status_code == 403
    r = await c.put(f"/lojas/{loja}/config/preco", json={})
    assert r.status_code == 422  # passou da autorizacao; o corpo e que esta vazio


async def test_admin_desativado_nao_entra_na_loja(ambiente: Ambiente) -> None:
    c, _, _, loja = ambiente
    await _logar_admin(ambiente, ativo=False)
    assert (await c.get(f"/lojas/{loja}/config/preco")).status_code == 403
