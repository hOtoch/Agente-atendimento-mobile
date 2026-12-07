"""Migration 0018 (spec 015): `regras_preco.sem_juros_ate`; sobe com dados, desce sem erro."""

import uuid

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from tests.integration.conftest import alembic_config, aplicar_migrations

pytestmark = pytest.mark.integration

INSERIR_REGRAS = (
    "INSERT INTO regras_preco (loja_id, max_parcelas, repassa_taxa, desconto_pix_tipo, "
    "aceita_entrada_mais_cartao, desconto_teto, desconto_degrau, oportunidade_ativa, "
    "oportunidade_dias_minimos, oportunidade_valor, oportunidade_conta_no_teto) "
    "VALUES (:loja, 12, true, 'nenhum', true, 100, 50, false, 0, 0, false)"
)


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


async def _sql(url: str, sql: str, **params: object) -> list[dict[str, object]]:
    engine = create_async_engine(url)
    try:
        async with engine.begin() as conn:
            r = await conn.execute(text(sql), params)
            return [dict(m) for m in r.mappings()] if r.returns_rows else []
    finally:
        await engine.dispose()


async def _tem_coluna(url: str) -> bool:
    linhas = await _sql(
        url,
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name = 'regras_preco' AND column_name = 'sem_juros_ate'",
    )
    return bool(linhas)


async def _nova_loja(url: str) -> uuid.UUID:
    loja = uuid.uuid4()
    await _sql(url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Loja')", id=loja)
    return loja


async def test_sobe_com_dados_e_desce_sem_erro(db_url: str) -> None:
    await aplicar_migrations(db_url, "0017")
    assert not await _tem_coluna(db_url)
    loja = await _nova_loja(db_url)
    await _sql(db_url, INSERIR_REGRAS, loja=loja)

    await aplicar_migrations(db_url, "head")
    assert await _tem_coluna(db_url)
    (regras,) = await _sql(db_url, "SELECT sem_juros_ate FROM regras_preco")
    assert regras["sem_juros_ate"] == 1  # lojas existentes: comportamento de hoje

    await _descer_para(db_url, "0017")
    assert not await _tem_coluna(db_url)
    (regras,) = await _sql(db_url, "SELECT max_parcelas FROM regras_preco")
    assert regras["max_parcelas"] == 12

    await aplicar_migrations(db_url, "head")


async def test_check_recusa_sem_juros_menor_que_1(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    loja = await _nova_loja(db_url)
    await _sql(db_url, INSERIR_REGRAS, loja=loja)
    await _sql(db_url, "UPDATE regras_preco SET sem_juros_ate = 3")
    with pytest.raises(IntegrityError):
        await _sql(db_url, "UPDATE regras_preco SET sem_juros_ate = 0")
