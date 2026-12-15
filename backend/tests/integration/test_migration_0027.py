"""Migration 0027 (spec 038): estado das taxas do ERP em `conexao_erp`; sobe com dados e desce."""

import uuid

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests.integration.conftest import alembic_config, aplicar_migrations

pytestmark = pytest.mark.integration

COLUNAS = ("usar_taxas_erp", "taxas_do_erp", "taxas_sincronizadas_em", "taxas_avisos")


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


async def _colunas(url: str) -> set[str]:
    linhas = await _sql(
        url,
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'conexao_erp'",
    )
    return {str(r["column_name"]) for r in linhas}


async def test_conexao_antiga_ganha_os_padroes_e_a_migration_desce(db_url: str) -> None:
    await aplicar_migrations(db_url, "0026")
    assert not set(COLUNAS) & await _colunas(db_url)
    loja = uuid.uuid4()
    await _sql(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Loja')", id=loja)
    await _sql(
        db_url,
        "INSERT INTO conexao_erp (loja_id, system_unit_id) VALUES (:id, 7)",
        id=loja,
    )

    await aplicar_migrations(db_url, "head")
    assert set(COLUNAS) <= await _colunas(db_url)
    linha = (await _sql(db_url, "SELECT * FROM conexao_erp WHERE loja_id = :id", id=loja))[0]
    assert linha["usar_taxas_erp"] is True
    assert linha["taxas_do_erp"] is False
    assert linha["taxas_sincronizadas_em"] is None
    assert linha["taxas_avisos"] == []

    await _descer_para(db_url, "0026")
    assert not set(COLUNAS) & await _colunas(db_url)
    assert len(await _sql(db_url, "SELECT 1 FROM conexao_erp WHERE loja_id = :id", id=loja)) == 1
