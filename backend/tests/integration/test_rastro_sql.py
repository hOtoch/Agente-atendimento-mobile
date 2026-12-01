"""Rastro de turnos no Postgres (#108): gravacao, leitura, isolamento por loja e limpeza."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.models import Conversa, Lead, Loja, RastroTurnoRow
from app.adapters.outbound.db.rastro import LeitorRastroSql, RastroSql
from app.infra.ganchos import rastro as ganchos_rastro
from app.infra.settings import Settings

pytestmark = pytest.mark.integration


async def _lead(session: AsyncSession, nome: str = "L") -> tuple[UUID, UUID, UUID]:
    loja = Loja(nome=nome)
    session.add(loja)
    await session.flush()
    lead = Lead(loja_id=loja.id, telefone="s1", canal="webchat")
    session.add(lead)
    await session.flush()
    conversa = Conversa(loja_id=loja.id, lead_id=lead.id, canal="webchat")
    session.add(conversa)
    await session.commit()
    return loja.id, lead.id, conversa.id


def _factory(session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(session.bind, expire_on_commit=False)


async def test_grava_e_le_em_ordem_com_rodada_crescente(session: AsyncSession) -> None:
    loja, lead, conversa = await _lead(session)
    repo = RastroSql(_factory(session))
    for n in range(3):
        await repo.gravar(
            loja_id=loja, lead_id=lead, conversa_id=conversa, dados={"texto_final": f"t{n}"}
        )

    turnos = await LeitorRastroSql(session).listar(loja, lead, 10)
    assert [t.rodada for t in turnos] == [1, 2, 3]
    assert [t.dados["texto_final"] for t in turnos] == ["t0", "t1", "t2"]
    assert all(t.conversa_id == conversa for t in turnos)
    ultimos = await LeitorRastroSql(session).listar(loja, lead, 2)
    assert [t.rodada for t in ultimos] == [2, 3]


async def test_isolamento_por_loja_e_existencia_do_lead(session: AsyncSession) -> None:
    loja, lead, conversa = await _lead(session, "A")
    outra, _, _ = await _lead(session, "B")
    await RastroSql(_factory(session)).gravar(
        loja_id=loja, lead_id=lead, conversa_id=conversa, dados={}
    )
    leitor = LeitorRastroSql(session)
    assert await leitor.lead_existe(loja, lead) is True
    assert await leitor.lead_existe(outra, lead) is False
    assert await leitor.listar(outra, lead, 10) == []


async def test_limpeza_remove_so_os_vencidos(session: AsyncSession) -> None:
    loja, lead, conversa = await _lead(session)
    agora = datetime(2026, 12, 1, 3, 30, tzinfo=UTC)
    for dias in (45, 31, 29, 1):
        session.add(
            RastroTurnoRow(
                loja_id=loja,
                lead_id=lead,
                conversa_id=conversa,
                rodada=dias,
                criado_em=agora - timedelta(days=dias),
                dados={},
            )
        )
    await session.commit()

    limpar = ganchos_rastro.criar_limpeza(
        _factory(session), Settings(rastro_dias=30), lambda: agora
    )
    assert await limpar() == 2
    restantes = (await session.execute(select(RastroTurnoRow.rodada).order_by("rodada"))).scalars()
    assert list(restantes) == [1, 29]
    assert await limpar() == 0


async def test_rastro_some_junto_com_o_lead(session: AsyncSession) -> None:
    loja, lead, conversa = await _lead(session)
    await RastroSql(_factory(session)).gravar(
        loja_id=loja, lead_id=lead, conversa_id=conversa, dados={}
    )
    await session.execute(text("DELETE FROM leads WHERE id = :i"), {"i": lead})
    await session.commit()
    assert (await session.execute(select(RastroTurnoRow))).first() is None
