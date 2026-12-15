"""API da conexao da loja com o ERP, com o app real e um banco de teste isolado."""

from collections.abc import AsyncIterator, Iterator
from typing import Any
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.infra.dependencias import get_session
from app.main import app
from tests.integration.conftest import aplicar_migrations
from tests.integration.lojas import criar_loja_no_banco

pytestmark = pytest.mark.integration

CORPO: dict[str, Any] = {
    "system_unit_id": 12,
    "filtro_loja": "Centro",
    "ativo": True,
    "intervalo_min": 30,
    "exportar_handoff": True,
}


@pytest.fixture
async def client(db_url: str) -> AsyncIterator[httpx.AsyncClient]:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)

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
    await engine.dispose()


async def _loja(client: httpx.AsyncClient) -> str:
    return await criar_loja_no_banco("Loja")


async def test_loja_sem_conexao_responde_config_vazia_e_nao_404(client: httpx.AsyncClient) -> None:
    loja = await _loja(client)
    r = await client.get(f"/lojas/{loja}/config/erp")
    assert r.status_code == 200
    assert r.json() == {
        "configurada": False,
        "provedor": "mercadophone",
        "system_unit_id": None,
        "filtro_loja": None,
        "ativo": False,
        "intervalo_min": 15,
        "exportar_handoff": False,
        "chave_configurada": False,
        "chave_atualizada_em": None,
        "ultima_sincronizacao_em": None,
        "ultimo_status": None,
        "ultimo_relatorio": None,
        "usar_taxas_erp": True,
        "taxas_do_erp": False,
    }


async def test_salva_e_le_de_volta_e_regrava(client: httpx.AsyncClient) -> None:
    loja = await _loja(client)
    r = await client.put(f"/lojas/{loja}/config/erp", json=CORPO)
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["configurada"] is True
    assert {k: corpo[k] for k in CORPO} == CORPO
    assert (await client.get(f"/lojas/{loja}/config/erp")).json() == corpo
    r2 = await client.put(
        f"/lojas/{loja}/config/erp", json={**CORPO, "ativo": False, "filtro_loja": None}
    )
    assert r2.status_code == 200
    atual = (await client.get(f"/lojas/{loja}/config/erp")).json()
    assert (atual["ativo"], atual["filtro_loja"]) == (False, None)


@pytest.mark.parametrize(
    ("campo", "valor"),
    [("system_unit_id", 0), ("intervalo_min", 4), ("intervalo_min", 1441)],
)
async def test_recusa_valores_invalidos_com_erro_por_campo(
    client: httpx.AsyncClient, campo: str, valor: int
) -> None:
    loja = await _loja(client)
    r = await client.put(f"/lojas/{loja}/config/erp", json={**CORPO, campo: valor})
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == campo
    assert (await client.get(f"/lojas/{loja}/config/erp")).json()["configurada"] is False


@pytest.mark.parametrize("campo", ["api_key", "chave", "token", "authorization"])
async def test_a_chave_nunca_e_aceita_nem_devolvida(client: httpx.AsyncClient, campo: str) -> None:
    loja = await _loja(client)
    r = await client.put(f"/lojas/{loja}/config/erp", json={**CORPO, campo: "segredo-123"})
    assert r.status_code == 422
    assert "segredo-123" not in r.text
    assert (await client.get(f"/lojas/{loja}/config/erp")).json()["configurada"] is False


async def test_status_da_sincronizacao_e_somente_leitura(client: httpx.AsyncClient) -> None:
    loja = await _loja(client)
    r = await client.put(f"/lojas/{loja}/config/erp", json={**CORPO, "ultimo_status": "ok"})
    assert r.status_code == 422


async def test_loja_inexistente_da_404(client: httpx.AsyncClient) -> None:
    assert (await client.get(f"/lojas/{uuid4()}/config/erp")).status_code == 404
    assert (await client.put(f"/lojas/{uuid4()}/config/erp", json=CORPO)).status_code == 404


# --- chave por loja (spec 025), com o banco real e o cofre Fernet ---------------------------------


@pytest.fixture
def cofre_real() -> Iterator[None]:
    from cryptography.fernet import Fernet

    from app.adapters.outbound.cripto.fernet import CofreFernet
    from app.infra.dependencias import get_cofre_segredos

    cofre = CofreFernet(Fernet.generate_key().decode())
    app.dependency_overrides[get_cofre_segredos] = lambda: cofre
    yield
    app.dependency_overrides.pop(get_cofre_segredos, None)


LINK = "https://platform.mercadophone.tech/mcp/platform/?key=mpl_abc12345segredo"


@pytest.mark.usefixtures("cofre_real")
async def test_chave_salva_cifrada_e_nunca_volta_na_api(
    client: httpx.AsyncClient, db_url: str
) -> None:
    loja = await _loja(client)
    r = await client.put(f"/lojas/{loja}/config/erp/chave", json={"chave": LINK})
    assert r.status_code == 200, r.text
    assert r.json()["configurada"] is True

    g = await client.get(f"/lojas/{loja}/config/erp")
    assert g.json()["chave_configurada"] is True
    assert g.json()["chave_atualizada_em"] is not None
    assert "abc12345segredo" not in r.text + g.text

    engine = create_async_engine(db_url)
    try:
        async with engine.connect() as conn:
            bruto = (
                await conn.execute(
                    text("SELECT valor_cifrado FROM credencial_erp WHERE loja_id = :l"),
                    {"l": loja},
                )
            ).scalar_one()
    finally:
        await engine.dispose()
    assert b"abc12345segredo" not in bytes(bruto)

    assert (await client.delete(f"/lojas/{loja}/config/erp/chave")).status_code == 204
    assert (await client.get(f"/lojas/{loja}/config/erp")).json()["chave_configurada"] is False


async def test_sem_chave_mestra_o_servidor_recusa_guardar_a_chave(
    client: httpx.AsyncClient,
) -> None:
    from app.adapters.outbound.cripto.fernet import CofreFernet
    from app.infra.dependencias import get_cofre_segredos

    cofre = CofreFernet(None)
    app.dependency_overrides[get_cofre_segredos] = lambda: cofre
    loja = await _loja(client)

    r = await client.put(f"/lojas/{loja}/config/erp/chave", json={"chave": LINK})

    assert r.status_code == 409
    assert r.json()["codigo"] == "cofre_indisponivel"
    assert (await client.get(f"/lojas/{loja}/config/erp")).json()["chave_configurada"] is False
