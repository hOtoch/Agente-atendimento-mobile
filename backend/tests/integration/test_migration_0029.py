"""Migration 0029 (spec 042): cadastro do ERP por loja e ultimo bom em `conexao_erp`."""

import uuid

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from tests.integration.conftest import alembic_config, aplicar_migrations

pytestmark = pytest.mark.integration

TABELAS = {"cadastro_erp_regras", "cadastro_erp_pendentes"}
COLUNAS = {"ultimo_bom_importados", "ultimo_bom_em"}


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


async def _colunas(url: str, tabela: str) -> set[str]:
    linhas = await _sql(
        url,
        "SELECT column_name FROM information_schema.columns WHERE table_name = :t",
        t=tabela,
    )
    return {str(r["column_name"]) for r in linhas}


async def _tabelas(url: str) -> set[str]:
    linhas = await _sql(url, "SELECT table_name FROM information_schema.tables")
    return {str(r["table_name"]) for r in linhas} & TABELAS


async def _loja_com_conexao(url: str, status: str | None, relatorio: str | None) -> uuid.UUID:
    loja = uuid.uuid4()
    await _sql(url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Loja')", id=loja)
    await _sql(
        url,
        "INSERT INTO conexao_erp (loja_id, system_unit_id, ultima_sincronizacao_em, "
        "ultimo_status, ultimo_relatorio) "
        "VALUES (:id, 7, '2026-12-14T10:00:00+00', :st, CAST(:rel AS jsonb))",
        id=loja,
        st=status,
        rel=relatorio,
    )
    return loja


async def test_sobe_preenche_o_ultimo_bom_e_desce(db_url: str) -> None:
    await aplicar_migrations(db_url, "0028")
    assert not await _tabelas(db_url)
    assert not COLUNAS & await _colunas(db_url, "conexao_erp")
    ok = await _loja_com_conexao(db_url, "ok", '{"importados": 42, "descartados": 3}')
    erro = await _loja_com_conexao(db_url, "erro", '{"importados": 9}')
    sem = await _loja_com_conexao(db_url, None, None)

    await aplicar_migrations(db_url, "head")
    assert await _tabelas(db_url) == TABELAS
    assert await _colunas(db_url, "conexao_erp") >= COLUNAS
    linhas = {
        r["loja_id"]: r
        for r in await _sql(
            db_url, "SELECT loja_id, ultimo_bom_importados, ultimo_bom_em FROM conexao_erp"
        )
    }
    assert linhas[ok]["ultimo_bom_importados"] == 42
    assert linhas[erro]["ultimo_bom_importados"] is None
    assert linhas[sem]["ultimo_bom_importados"] is None
    assert linhas[ok]["ultimo_bom_em"] is not None
    assert linhas[erro]["ultimo_bom_em"] is None

    await _descer_para(db_url, "0028")
    assert not await _tabelas(db_url)
    assert not COLUNAS & await _colunas(db_url, "conexao_erp")
    assert len(await _sql(db_url, "SELECT 1 FROM conexao_erp")) == 3


async def test_pendentes_tem_unique_por_produto_e_check_de_status(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    loja = uuid.uuid4()
    await _sql(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Loja')", id=loja)
    insert = (
        "INSERT INTO cadastro_erp_pendentes (id, loja_id, erp_produto_id, sku, assinatura, item, "
        "motivos, parcial, status_sugestao, criado_em) VALUES (:id, :loja, 1, 'MP-1', :ass, "
        "'{}', '[]', '{}', :st, now())"
    )
    ass = "a" * 64
    await _sql(db_url, insert, id=uuid.uuid4(), loja=loja, ass=ass, st="sugerida")
    with pytest.raises(IntegrityError):
        await _sql(db_url, insert, id=uuid.uuid4(), loja=loja, ass=ass, st="sugerida")
    with pytest.raises(IntegrityError):
        await _sql(
            db_url,
            insert.replace("1, 'MP-1'", "2, 'MP-2'"),
            id=uuid.uuid4(),
            loja=loja,
            ass=ass,
            st="outro",
        )
