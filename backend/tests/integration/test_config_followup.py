"""Prazo para a IA voltar a atender (`retorno_ia_minutos`): gravacao, leitura, padrao e CHECK."""

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.followup import RepositorioConfigFollowupSql
from app.adapters.outbound.db.models import ConfigFollowupRow, Loja
from app.domain.followup import ConfigFollowup

pytestmark = pytest.mark.integration


async def _loja(session: AsyncSession) -> Loja:
    loja = Loja(nome="L")
    session.add(loja)
    await session.commit()
    return loja


async def test_loja_sem_linha_usa_o_padrao_de_5_minutos(session: AsyncSession) -> None:
    loja = await _loja(session)
    assert (await RepositorioConfigFollowupSql(session).obter(loja.id)).retorno_ia_minutos == 5


@pytest.mark.parametrize("minutos", [2, 10, 60, None])
async def test_grava_e_le_o_prazo(session: AsyncSession, minutos: int | None) -> None:
    loja = await _loja(session)
    repo = RepositorioConfigFollowupSql(session)
    await repo.salvar(loja.id, ConfigFollowup(retorno_ia_minutos=minutos))
    await session.commit()
    assert (await repo.obter(loja.id)).retorno_ia_minutos == minutos


async def test_regravar_troca_o_prazo(session: AsyncSession) -> None:
    loja = await _loja(session)
    repo = RepositorioConfigFollowupSql(session)
    await repo.salvar(loja.id, ConfigFollowup(retorno_ia_minutos=None))
    await repo.salvar(loja.id, ConfigFollowup(retorno_ia_minutos=15))
    await session.commit()
    assert (await repo.obter(loja.id)).retorno_ia_minutos == 15


async def test_linha_sem_o_campo_nasce_com_5_no_banco(session: AsyncSession) -> None:
    loja = await _loja(session)
    await session.execute(
        text("INSERT INTO config_followup (loja_id) VALUES (:id)"), {"id": loja.id}
    )
    await session.commit()
    row = await session.get(ConfigFollowupRow, loja.id, populate_existing=True)
    assert row is not None and row.retorno_ia_minutos == 5


@pytest.mark.parametrize("minutos", [1, 61, 0, -5])
async def test_check_do_banco_recusa_prazo_fora_da_faixa(
    session: AsyncSession, minutos: int
) -> None:
    loja = await _loja(session)
    with pytest.raises(IntegrityError):
        await session.execute(
            text("INSERT INTO config_followup (loja_id, retorno_ia_minutos) VALUES (:id, :m)"),
            {"id": loja.id, "m": minutos},
        )
    await session.rollback()
