"""Equipe no Postgres real: repositorio, lojas, script e o 403 na requisicao seguinte."""

from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import UUID

import httpx
import pytest
from arq.connections import ArqRedis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.auth.equipe import LeitorLojasSql
from app.adapters.outbound.auth.sessoes import SessoesRedis
from app.adapters.outbound.auth.usuarios import RepositorioUsuariosSql
from app.adapters.outbound.db.config import RepositorioLojasSql
from app.infra.dependencias import get_session, get_sessoes
from app.main import app
from tests.integration.conftest import aplicar_migrations
from tests.unit.scripts.test_equipe import carregar_equipe

pytestmark = pytest.mark.integration

equipe_script = carregar_equipe()


async def _usuario(session: AsyncSession, nome: str, email: str) -> tuple[UUID, UUID]:
    loja = await RepositorioLojasSql(session).criar(nome)
    usuario = await RepositorioUsuariosSql(session).criar(loja, email, "h", senha_provisoria=False)
    await session.commit()
    return loja, usuario.id


async def test_repositorio_define_e_lista_equipe(session: AsyncSession) -> None:
    _, comum = await _usuario(session, "Loja A", "a@a.com")
    _, membro = await _usuario(session, "Loja B", "b@b.com")
    repo = RepositorioUsuariosSql(session)
    usuario = await repo.obter_por_id(comum)
    assert usuario is not None and usuario.equipe is False

    await repo.definir_equipe(membro, True)
    atual = await repo.obter_por_id(membro)
    assert atual is not None and atual.equipe is True
    assert [u.email for u in await repo.listar_equipe()] == ["b@b.com"]

    await repo.definir_equipe(membro, False)
    assert await repo.listar_equipe() == []


async def test_leitor_de_lojas_lista_todas_por_nome(session: AsyncSession) -> None:
    await _usuario(session, "Zeta", "z@z.com")
    await _usuario(session, "Alfa", "a@a.com")
    lojas = await LeitorLojasSql(session).listar()
    assert [loja.nome for loja in lojas] == ["Alfa", "Zeta"]


async def test_script_marca_e_desmarca_no_banco(db_url: str, session: AsyncSession) -> None:
    _, usuario = await _usuario(session, "Loja A", "dono@a.com")
    assert await equipe_script.executar(["--marcar", "--email", "Dono@A.com"], db_url) == 0
    session.expire_all()
    marcado = await RepositorioUsuariosSql(session).obter_por_id(usuario)
    assert marcado is not None and marcado.equipe is True

    assert await equipe_script.executar(["--desmarcar", "--email", "dono@a.com"], db_url) == 0
    session.expire_all()
    desmarcado = await RepositorioUsuariosSql(session).obter_por_id(usuario)
    assert desmarcado is not None and desmarcado.equipe is False
    assert await equipe_script.executar(["--marcar", "--email", "x@x.com"], db_url) == 2


@pytest.fixture
async def client(
    db_url: str, redis_pool: ArqRedis, prefixo_redis: str
) -> AsyncIterator[httpx.AsyncClient]:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    sessoes = SessoesRedis(redis_pool, ttl_s=60, prefixo=prefixo_redis)

    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = _sessao
    app.dependency_overrides[get_sessoes] = lambda: sessoes
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c
    app.dependency_overrides.clear()
    async for chave in redis_pool.scan_iter(match=f"{prefixo_redis}*"):
        await redis_pool.delete(chave)
    await engine.dispose()


@pytest.mark.autenticacao_real
async def test_desmarcar_pelo_script_da_403_na_proxima_requisicao(
    client: httpx.AsyncClient, db_url: str, redis_pool: ArqRedis, prefixo_redis: str
) -> None:
    engine = create_async_engine(db_url)
    async with async_sessionmaker(engine, expire_on_commit=False)() as s:
        loja, usuario = await _usuario(s, "Loja A", "eq@a.com")
        await _usuario(s, "Loja B", "b@b.com")
    await engine.dispose()
    token = await SessoesRedis(redis_pool, ttl_s=60, prefixo=prefixo_redis).criar(usuario, loja)
    client.cookies.set("sessao", token)

    assert (await client.get("/equipe/lojas")).status_code == 403  # ainda nao e equipe
    assert await equipe_script.executar(["--marcar", "--email", "eq@a.com"], db_url) == 0
    r = await client.get("/equipe/lojas")
    assert r.status_code == 200 and {x["nome"] for x in r.json()} == {"Loja A", "Loja B"}
    assert (await client.get("/auth/eu")).json()["equipe"] is True

    assert await equipe_script.executar(["--desmarcar", "--email", "eq@a.com"], db_url) == 0
    assert (await client.get("/equipe/lojas")).status_code == 403
    assert (await client.get("/auth/eu")).json()["equipe"] is False
