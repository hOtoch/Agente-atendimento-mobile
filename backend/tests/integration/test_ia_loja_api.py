"""API da pausa da IA pelo dono (spec 044), com o app real e um banco de teste isolado."""

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.infra.dependencias import get_session
from app.main import app
from tests.integration.conftest import aplicar_migrations
from tests.integration.lojas import criar_loja_no_banco

pytestmark = pytest.mark.integration


@pytest.fixture
async def factory(db_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def client(
    factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[httpx.AsyncClient]:
    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            try:
                yield s
            except BaseException:
                await s.rollback()
                raise

    app.dependency_overrides[get_session] = _sessao
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c
    app.dependency_overrides.clear()


async def _situacao(factory: async_sessionmaker[AsyncSession], loja: str, valor: str) -> None:
    async with factory() as s:
        await s.execute(
            text("UPDATE lojas SET situacao_agente = :v WHERE id = :i"),
            {"v": valor, "i": UUID(loja)},
        )
        await s.commit()


async def _pausa_gravada(factory: async_sessionmaker[AsyncSession], loja: str) -> bool:
    async with factory() as s:
        r = await s.execute(text("SELECT ia_pausada FROM lojas WHERE id = :i"), {"i": UUID(loja)})
        return bool(r.scalar_one())


async def test_loja_nova_nao_esta_pausada(client: httpx.AsyncClient) -> None:
    loja = await criar_loja_no_banco("Loja")
    r = await client.get(f"/lojas/{loja}/ia")
    assert r.status_code == 200
    assert r.json() == {"situacao": "aguardando_onboarding", "pausada": False, "ligada": False}


async def test_put_pausa_e_o_get_devolve(
    client: httpx.AsyncClient, factory: async_sessionmaker[AsyncSession]
) -> None:
    loja = await criar_loja_no_banco("Loja")
    await _situacao(factory, loja, "liberado")
    r = await client.get(f"/lojas/{loja}/ia")
    assert r.json() == {"situacao": "liberado", "pausada": False, "ligada": True}

    r = await client.put(f"/lojas/{loja}/ia", json={"pausada": True})
    assert r.status_code == 200
    assert r.json() == {"situacao": "liberado", "pausada": True, "ligada": False}
    r = await client.get(f"/lojas/{loja}/ia")
    assert r.json() == {"situacao": "liberado", "pausada": True, "ligada": False}
    assert await _pausa_gravada(factory, loja) is True

    r = await client.put(f"/lojas/{loja}/ia", json={"pausada": False})
    assert r.json() == {"situacao": "liberado", "pausada": False, "ligada": True}


async def test_grava_a_pausa_em_qualquer_situacao(
    client: httpx.AsyncClient, factory: async_sessionmaker[AsyncSession]
) -> None:
    loja = await criar_loja_no_banco("Loja")  # aguardando_onboarding
    r = await client.put(f"/lojas/{loja}/ia", json={"pausada": True})
    assert r.status_code == 200
    assert r.json() == {"situacao": "aguardando_onboarding", "pausada": True, "ligada": False}
    assert await _pausa_gravada(factory, loja) is True


async def test_loja_inexistente_e_404(client: httpx.AsyncClient) -> None:
    assert (await client.get(f"/lojas/{uuid4()}/ia")).status_code == 404
    r = await client.put(f"/lojas/{uuid4()}/ia", json={"pausada": True})
    assert r.status_code == 404


async def test_corpo_invalido_e_422(client: httpx.AsyncClient) -> None:
    loja = await criar_loja_no_banco("Loja")
    assert (await client.put(f"/lojas/{loja}/ia", json={})).status_code == 422
    assert (await client.put(f"/lojas/{loja}/ia", json={"pausada": "talvez"})).status_code == 422


async def test_suspender_e_liberar_pela_equipe_nao_apagam_a_pausa(
    client: httpx.AsyncClient, factory: async_sessionmaker[AsyncSession]
) -> None:
    loja = await criar_loja_no_banco("Loja")
    await _situacao(factory, loja, "liberado")
    await client.put(f"/lojas/{loja}/ia", json={"pausada": True})
    await _situacao(factory, loja, "suspenso")
    await _situacao(factory, loja, "liberado")
    r = await client.get(f"/lojas/{loja}/ia")
    assert r.json() == {"situacao": "liberado", "pausada": True, "ligada": False}
