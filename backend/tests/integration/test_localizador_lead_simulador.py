"""Localizador do lead do Simulador no Postgres (#160)."""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.models import Lead, Loja
from app.adapters.outbound.db.simulador import LocalizadorLeadSimuladorSql

pytestmark = pytest.mark.integration


async def test_acha_o_lead_da_sessao_na_loja_e_no_canal(session: AsyncSession) -> None:
    loja, outra = Loja(nome="A"), Loja(nome="B")
    session.add_all([loja, outra])
    await session.flush()
    alvo = Lead(loja_id=loja.id, telefone="sessao-1", canal="webchat")
    session.add_all(
        [
            alvo,
            Lead(loja_id=loja.id, telefone="sessao-1", canal="whatsapp"),
            Lead(loja_id=outra.id, telefone="sessao-1", canal="webchat"),
            Lead(loja_id=loja.id, telefone="sessao-2", canal="webchat"),
        ]
    )
    await session.commit()

    localizador = LocalizadorLeadSimuladorSql(session)
    assert await localizador.lead_da_sessao(loja.id, "sessao-1") == alvo.id
    assert await localizador.lead_da_sessao(loja.id, "sessao-9") is None


async def test_ignora_outra_loja_e_outro_canal(session: AsyncSession) -> None:
    loja, outra = Loja(nome="A"), Loja(nome="B")
    session.add_all([loja, outra])
    await session.flush()
    session.add_all(
        [
            Lead(loja_id=loja.id, telefone="s", canal="whatsapp"),
            Lead(loja_id=outra.id, telefone="s", canal="webchat"),
        ]
    )
    await session.commit()

    localizador = LocalizadorLeadSimuladorSql(session)
    assert await localizador.lead_da_sessao(loja.id, "s") is None
