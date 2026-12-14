"""API do horario da IA (spec 034), com o app real e um banco de teste isolado."""

from collections.abc import AsyncIterator
from typing import Any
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

ABERTO = {"aberto": True, "inicio": "09:00", "fim": "18:00"}
FECHADO = {"aberto": False, "inicio": None, "fim": None}
PROPRIO: dict[str, Any] = {"modo": "proprio", "dias": [ABERTO] * 5 + [FECHADO, FECHADO]}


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


async def _linhas(factory: async_sessionmaker[AsyncSession], loja: str) -> int:
    async with factory() as s:
        r = await s.execute(
            text("SELECT count(*) FROM horario_ia WHERE loja_id = :i"), {"i": UUID(loja)}
        )
        return int(r.scalar_one())


async def test_loja_sem_configuracao_vem_24h(client: httpx.AsyncClient) -> None:
    loja = await criar_loja_no_banco("Loja")
    r = await client.get(f"/lojas/{loja}/config/horario-ia")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["modo"] == "24h"
    assert len(corpo["dias"]) == 7


async def test_put_proprio_grava_e_o_get_devolve(
    client: httpx.AsyncClient, factory: async_sessionmaker[AsyncSession]
) -> None:
    loja = await criar_loja_no_banco("Loja")
    r = await client.put(f"/lojas/{loja}/config/horario-ia", json=PROPRIO)
    assert r.status_code == 200
    assert r.json() == PROPRIO
    r = await client.get(f"/lojas/{loja}/config/horario-ia")
    assert r.json() == PROPRIO
    assert await _linhas(factory, loja) == 1


async def test_put_proprio_de_novo_troca_a_grade(
    client: httpx.AsyncClient, factory: async_sessionmaker[AsyncSession]
) -> None:
    loja = await criar_loja_no_banco("Loja")
    await client.put(f"/lojas/{loja}/config/horario-ia", json=PROPRIO)
    nova = {"modo": "proprio", "dias": [{"aberto": True, "inicio": "08:30", "fim": "12:00"}] * 7}
    await client.put(f"/lojas/{loja}/config/horario-ia", json=nova)
    assert (await client.get(f"/lojas/{loja}/config/horario-ia")).json() == nova
    assert await _linhas(factory, loja) == 1


async def test_put_24h_apaga_a_linha_e_ignora_os_dias(
    client: httpx.AsyncClient, factory: async_sessionmaker[AsyncSession]
) -> None:
    loja = await criar_loja_no_banco("Loja")
    await client.put(f"/lojas/{loja}/config/horario-ia", json=PROPRIO)
    r = await client.put(f"/lojas/{loja}/config/horario-ia", json={"modo": "24h", "dias": []})
    assert r.status_code == 200
    assert r.json()["modo"] == "24h"
    assert await _linhas(factory, loja) == 0
    assert (await client.get(f"/lojas/{loja}/config/horario-ia")).json()["modo"] == "24h"


async def test_put_24h_sem_a_lista_de_dias(client: httpx.AsyncClient) -> None:
    loja = await criar_loja_no_banco("Loja")
    r = await client.put(f"/lojas/{loja}/config/horario-ia", json={"modo": "24h"})
    assert r.status_code == 200


async def test_inicio_nao_anterior_ao_fim_da_422_no_campo_do_dia(
    client: httpx.AsyncClient, factory: async_sessionmaker[AsyncSession]
) -> None:
    loja = await criar_loja_no_banco("Loja")
    dias = [ABERTO] * 7
    dias[3] = {"aberto": True, "inicio": "18:00", "fim": "09:00"}
    r = await client.put(f"/lojas/{loja}/config/horario-ia", json={"modo": "proprio", "dias": dias})
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == "dias[3].fim"
    assert await _linhas(factory, loja) == 0


async def test_nenhum_dia_aberto_da_422_em_dias(client: httpx.AsyncClient) -> None:
    loja = await criar_loja_no_banco("Loja")
    r = await client.put(
        f"/lojas/{loja}/config/horario-ia", json={"modo": "proprio", "dias": [FECHADO] * 7}
    )
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == "dias"


async def test_sete_dias_obrigatorios(client: httpx.AsyncClient) -> None:
    loja = await criar_loja_no_banco("Loja")
    r = await client.put(
        f"/lojas/{loja}/config/horario-ia", json={"modo": "proprio", "dias": [ABERTO] * 6}
    )
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == "dias"


async def test_dia_aberto_sem_hora_da_422_no_campo(client: httpx.AsyncClient) -> None:
    loja = await criar_loja_no_banco("Loja")
    dias = [ABERTO] * 7
    dias[1] = {"aberto": True, "inicio": None, "fim": "18:00"}
    r = await client.put(f"/lojas/{loja}/config/horario-ia", json={"modo": "proprio", "dias": dias})
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == "dias[1].inicio"


async def test_hora_mal_formada_da_422(client: httpx.AsyncClient) -> None:
    loja = await criar_loja_no_banco("Loja")
    dias = [ABERTO] * 7
    dias[0] = {"aberto": True, "inicio": "9h", "fim": "18:00"}
    r = await client.put(f"/lojas/{loja}/config/horario-ia", json={"modo": "proprio", "dias": dias})
    assert r.status_code == 422


async def test_loja_inexistente_da_404(client: httpx.AsyncClient) -> None:
    assert (await client.get(f"/lojas/{uuid4()}/config/horario-ia")).status_code == 404
    r = await client.put(f"/lojas/{uuid4()}/config/horario-ia", json=PROPRIO)
    assert r.status_code == 404
