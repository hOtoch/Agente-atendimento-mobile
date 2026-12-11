"""Migration 0019 (spec 024): `regras_preco.desconto_teto_pct`; sobe com dados, desce sem erro."""

import uuid

import pytest

from tests.integration.conftest import aplicar_migrations
from tests.integration.test_migration_0018 import INSERIR_REGRAS, _descer_para, _nova_loja, _sql

pytestmark = pytest.mark.integration


async def _tem_coluna(url: str) -> bool:
    linhas = await _sql(
        url,
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name = 'regras_preco' AND column_name = 'desconto_teto_pct'",
    )
    return bool(linhas)


async def test_sobe_com_dados_e_desce_sem_erro(db_url: str) -> None:
    await aplicar_migrations(db_url, "0018")
    assert not await _tem_coluna(db_url)
    loja: uuid.UUID = await _nova_loja(db_url)
    await _sql(db_url, INSERIR_REGRAS, loja=loja)

    await aplicar_migrations(db_url, "head")
    assert await _tem_coluna(db_url)
    (regras,) = await _sql(db_url, "SELECT desconto_teto, desconto_teto_pct FROM regras_preco")
    assert regras["desconto_teto_pct"] is None  # lojas existentes: teto em reais, sem mudanca
    assert regras["desconto_teto"] == 100

    await _sql(db_url, "UPDATE regras_preco SET desconto_teto_pct = 7.5")

    await _descer_para(db_url, "0018")
    assert not await _tem_coluna(db_url)
    (regras,) = await _sql(db_url, "SELECT desconto_teto FROM regras_preco")
    assert regras["desconto_teto"] == 100

    await aplicar_migrations(db_url, "head")


async def test_coluna_e_numeric_5_2(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    (col,) = await _sql(
        db_url,
        "SELECT numeric_precision AS p, numeric_scale AS s, is_nullable AS n "
        "FROM information_schema.columns "
        "WHERE table_name = 'regras_preco' AND column_name = 'desconto_teto_pct'",
    )
    assert (col["p"], col["s"], col["n"]) == (5, 2, "YES")
