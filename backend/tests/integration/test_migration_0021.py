"""Migration 0021 (spec 028): `troca_loja.mostrar_valor_troca`; sobe com dados, desce sem erro."""

import pytest

from tests.integration.conftest import aplicar_migrations
from tests.integration.test_migration_0018 import _descer_para, _nova_loja, _sql

pytestmark = pytest.mark.integration


async def _tem_tabela(url: str) -> bool:
    linhas = await _sql(
        url, "SELECT 1 FROM information_schema.tables WHERE table_name = 'troca_loja'"
    )
    return bool(linhas)


async def test_sobe_com_lojas_existentes_e_desce_sem_erro(db_url: str) -> None:
    await aplicar_migrations(db_url, "0020")
    assert not await _tem_tabela(db_url)
    loja = await _nova_loja(db_url)

    await aplicar_migrations(db_url, "head")
    assert await _tem_tabela(db_url)
    # lojas existentes: sem linha = opcao desmarcada; a linha nova nasce com padrao false
    assert await _sql(db_url, "SELECT 1 FROM troca_loja") == []
    await _sql(db_url, "INSERT INTO troca_loja (loja_id) VALUES (:id)", id=loja)
    (linha,) = await _sql(db_url, "SELECT mostrar_valor_troca FROM troca_loja")
    assert linha["mostrar_valor_troca"] is False

    await _descer_para(db_url, "0020")
    assert not await _tem_tabela(db_url)
    assert await _sql(db_url, "SELECT 1 FROM lojas")  # a loja segue la

    await aplicar_migrations(db_url, "head")
