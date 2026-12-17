"""API do horario da loja em grade (spec 053), com o app real e um banco de teste isolado."""

import json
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
SABADO = {"aberto": True, "inicio": "09:00", "fim": "13:00"}
FECHADO = {"aberto": False, "inicio": None, "fim": None}
GRADE: dict[str, Any] = {
    "dias": [ABERTO] * 5 + [SABADO, FECHADO],
    "observacao": "Feriados: fechado",
}
TEXTO_ANTIGO = {
    "Segunda a sexta": "9h às 19h",
    "Sábado": "9h às 17h",
    "Domingo e feriados": "Fechado",
}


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


async def _horarios_salvos(
    factory: async_sessionmaker[AsyncSession], loja: str
) -> tuple[dict[str, str], str]:
    async with factory() as s:
        r = await s.execute(
            text("SELECT horarios, horario_observacao FROM perfil_loja WHERE loja_id = :i"),
            {"i": UUID(loja)},
        )
        horarios, obs = r.one()
        return dict(horarios), obs


async def _perfil_com_texto_antigo(
    factory: async_sessionmaker[AsyncSession], loja: str, horarios: dict[str, str]
) -> None:
    async with factory() as s:
        await s.execute(
            text(
                "INSERT INTO perfil_loja (loja_id, nome_exibicao, horarios) "
                "VALUES (:i, 'Loja', CAST(:h AS jsonb))"
            ),
            {"i": UUID(loja), "h": json.dumps(horarios)},
        )
        await s.commit()


async def test_put_grava_a_grade_canonica_e_o_get_devolve(
    client: httpx.AsyncClient, factory: async_sessionmaker[AsyncSession]
) -> None:
    loja = await criar_loja_no_banco("Loja")
    r = await client.put(f"/lojas/{loja}/config/horario-loja", json=GRADE)
    assert r.status_code == 200
    esperado = {"cadastrado": True, **GRADE, "texto_antigo": None}
    assert r.json() == esperado
    assert (await client.get(f"/lojas/{loja}/config/horario-loja")).json() == esperado

    horarios, obs = await _horarios_salvos(factory, loja)
    assert horarios == {
        "seg": "09:00-18:00",
        "ter": "09:00-18:00",
        "qua": "09:00-18:00",
        "qui": "09:00-18:00",
        "sex": "09:00-18:00",
        "sab": "09:00-13:00",
    }
    assert obs == "Feriados: fechado"


async def test_loja_sem_perfil_vem_nao_cadastrada_com_dias_de_exemplo(
    client: httpx.AsyncClient,
) -> None:
    loja = await criar_loja_no_banco("Loja")
    r = await client.get(f"/lojas/{loja}/config/horario-loja")
    assert r.status_code == 200
    assert r.json() == {
        "cadastrado": False,
        "dias": [ABERTO] * 5 + [SABADO, FECHADO],
        "observacao": "",
        "texto_antigo": None,
    }


async def test_texto_ilegivel_fica_intacto_e_o_get_mostra_o_texto_antigo(
    client: httpx.AsyncClient, factory: async_sessionmaker[AsyncSession]
) -> None:
    loja = await criar_loja_no_banco("Loja")
    antigo = {"Seg a sáb comercial": "9h às 18h", "Domingo": "Fechado"}
    await _perfil_com_texto_antigo(factory, loja, antigo)
    corpo = (await client.get(f"/lojas/{loja}/config/horario-loja")).json()
    assert corpo["cadastrado"] is False
    assert corpo["dias"] == [ABERTO] * 5 + [SABADO, FECHADO]
    assert set(corpo["texto_antigo"].split("; ")) == {
        "Seg a sáb comercial: 9h às 18h",
        "Domingo: Fechado",
    }
    assert (await _horarios_salvos(factory, loja))[0] == antigo


async def test_put_sobre_texto_antigo_troca_pela_grade(
    client: httpx.AsyncClient, factory: async_sessionmaker[AsyncSession]
) -> None:
    loja = await criar_loja_no_banco("Loja")
    await _perfil_com_texto_antigo(factory, loja, TEXTO_ANTIGO)
    r = await client.put(f"/lojas/{loja}/config/horario-loja", json=GRADE)
    assert r.status_code == 200 and r.json()["cadastrado"] is True
    horarios, _ = await _horarios_salvos(factory, loja)
    assert set(horarios) == {"seg", "ter", "qua", "qui", "sex", "sab"}


@pytest.mark.parametrize(
    ("dias", "caminho"),
    [
        ([FECHADO] * 7, "dias"),
        (
            [ABERTO] * 3 + [{"aberto": True, "inicio": "18:00", "fim": "09:00"}] + [FECHADO] * 3,
            "dias[3].fim",
        ),
        (
            [ABERTO] * 2 + [{"aberto": True, "inicio": "09:00", "fim": "09:00"}] + [FECHADO] * 4,
            "dias[2].fim",
        ),
        ([ABERTO] * 6, "dias"),
        (
            [ABERTO] * 2 + [{"aberto": True, "inicio": None, "fim": "18:00"}] + [FECHADO] * 4,
            "dias[2].inicio",
        ),
        (
            [ABERTO] * 2 + [{"aberto": True, "inicio": "09:00", "fim": None}] + [FECHADO] * 4,
            "dias[2].fim",
        ),
    ],
)
async def test_put_invalido_da_422_no_campo(
    client: httpx.AsyncClient,
    factory: async_sessionmaker[AsyncSession],
    dias: list[dict[str, Any]],
    caminho: str,
) -> None:
    loja = await criar_loja_no_banco("Loja")
    r = await client.put(f"/lojas/{loja}/config/horario-loja", json={"dias": dias})
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == caminho
    assert (await client.get(f"/lojas/{loja}/config/horario-loja")).json()["cadastrado"] is False


async def test_observacao_longa_da_422(client: httpx.AsyncClient) -> None:
    loja = await criar_loja_no_banco("Loja")
    corpo = {**GRADE, "observacao": "x" * 201}
    r = await client.put(f"/lojas/{loja}/config/horario-loja", json=corpo)
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == "observacao"


async def test_loja_inexistente_da_404(client: httpx.AsyncClient) -> None:
    for chamada in (
        client.get(f"/lojas/{uuid4()}/config/horario-loja"),
        client.put(f"/lojas/{uuid4()}/config/horario-loja", json=GRADE),
    ):
        assert (await chamada).status_code == 404


async def test_put_perfil_nao_mexe_no_horario(
    client: httpx.AsyncClient, factory: async_sessionmaker[AsyncSession]
) -> None:
    loja = await criar_loja_no_banco("Loja")
    await client.put(f"/lojas/{loja}/config/horario-loja", json=GRADE)
    r = await client.put(
        f"/lojas/{loja}/config/perfil",
        json={"nome_exibicao": "Loja Nova", "horarios": {"seg-sex": "08:00-12:00"}},
    )
    assert r.status_code == 200
    assert r.json()["horarios"]["seg"] == "09:00-18:00"
    assert "seg-sex" not in r.json()["horarios"]
    horarios, obs = await _horarios_salvos(factory, loja)
    assert horarios["seg"] == "09:00-18:00" and "seg-sex" not in horarios
    assert obs == "Feriados: fechado"
    corpo = (await client.get(f"/lojas/{loja}/config/horario-loja")).json()
    assert corpo["cadastrado"] is True and corpo["observacao"] == "Feriados: fechado"


async def test_put_perfil_numa_loja_nova_nasce_sem_horario(client: httpx.AsyncClient) -> None:
    loja = await criar_loja_no_banco("Loja")
    r = await client.put(
        f"/lojas/{loja}/config/perfil",
        json={"nome_exibicao": "Loja", "horarios": {"seg": "08:00-12:00"}},
    )
    assert r.status_code == 200 and r.json()["horarios"] == {}
