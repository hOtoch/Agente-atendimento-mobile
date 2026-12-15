"""Migration 0028 (spec 044): `lojas.ia_pausada`; lojas antigas ficam sem pausa; migration desce."""

import uuid

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests.integration.conftest import alembic_config, aplicar_migrations

pytestmark = pytest.mark.integration


async def _sql(url: str, sql: str, **params: object) -> list[dict[str, object]]:
    engine = create_async_engine(url)
    try:
        async with engine.begin() as conn:
            r = await conn.execute(text(sql), params)
            return [dict(m) for m in r.mappings()] if r.returns_rows else []
    finally:
        await engine.dispose()


async def _descer_para(url: str, revisao: str) -> None:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:

            def _rodar(sync_conn) -> None:  # type: ignore[no-untyped-def]
                cfg = alembic_config(url)
                cfg.attributes["connection"] = sync_conn
                command.downgrade(cfg, revisao)

            await conn.run_sync(_rodar)
            await conn.commit()
    finally:
        await engine.dispose()


async def _tem_coluna(url: str) -> bool:
    linhas = await _sql(
        url,
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name = 'lojas' AND column_name = 'ia_pausada'",
    )
    return bool(linhas)


async def test_loja_antiga_nao_fica_pausada_e_a_migration_desce(db_url: str) -> None:
    await aplicar_migrations(db_url, "0027")
    assert not await _tem_coluna(db_url)
    loja = uuid.uuid4()
    await _sql(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Loja')", id=loja)

    await aplicar_migrations(db_url, "head")
    assert await _tem_coluna(db_url)
    linha = (await _sql(db_url, "SELECT ia_pausada FROM lojas WHERE id = :id", id=loja))[0]
    assert linha["ia_pausada"] is False

    await _descer_para(db_url, "0027")
    assert not await _tem_coluna(db_url)
    assert len(await _sql(db_url, "SELECT 1 FROM lojas WHERE id = :id", id=loja)) == 1
