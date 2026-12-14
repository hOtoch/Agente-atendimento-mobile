"""Leitura do "ja avisou neste periodo?" com Postgres real (spec 034, SCRUM-203)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.horario_ia_eventos import LeituraAvisoForaDoHorarioSql
from app.adapters.outbound.db.models import Evento, Lead, Loja
from app.domain.horario_ia import EVENTO_FORA_DO_HORARIO

pytestmark = pytest.mark.integration

DESDE = datetime(2026, 12, 14, 21, 0, tzinfo=UTC)


async def _lead(session: AsyncSession) -> tuple[UUID, UUID]:
    loja = Loja(nome="L")
    session.add(loja)
    await session.flush()
    lead = Lead(loja_id=loja.id, telefone=uuid4().hex[:11], canal="whatsapp", dono="ia")
    session.add(lead)
    await session.flush()
    return loja.id, lead.id


async def _evento(
    session: AsyncSession,
    loja: UUID,
    lead: UUID,
    em: datetime,
    *,
    avisou: bool,
    tipo: str = EVENTO_FORA_DO_HORARIO,
) -> None:
    session.add(
        Evento(loja_id=loja, lead_id=lead, tipo=tipo, payload={"avisou": avisou}, criado_em=em)
    )
    await session.flush()


async def test_avisou_depois_do_inicio_do_periodo(session: AsyncSession) -> None:
    loja, lead = await _lead(session)
    await _evento(session, loja, lead, DESDE + timedelta(minutes=5), avisou=True)
    assert await LeituraAvisoForaDoHorarioSql(session).ja_avisou_desde(loja, lead, DESDE)


async def test_aviso_do_periodo_anterior_nao_conta(session: AsyncSession) -> None:
    loja, lead = await _lead(session)
    await _evento(session, loja, lead, DESDE - timedelta(hours=20), avisou=True)
    assert not await LeituraAvisoForaDoHorarioSql(session).ja_avisou_desde(loja, lead, DESDE)


async def test_evento_sem_aviso_nao_conta(session: AsyncSession) -> None:
    loja, lead = await _lead(session)
    await _evento(session, loja, lead, DESDE + timedelta(minutes=5), avisou=False)
    assert not await LeituraAvisoForaDoHorarioSql(session).ja_avisou_desde(loja, lead, DESDE)


async def test_outro_tipo_de_evento_e_outro_lead_nao_contam(session: AsyncSession) -> None:
    loja, lead = await _lead(session)
    _, outro = await _lead(session)
    await _evento(session, loja, lead, DESDE + timedelta(minutes=5), avisou=True, tipo="handoff")
    assert not await LeituraAvisoForaDoHorarioSql(session).ja_avisou_desde(loja, lead, DESDE)
    # o evento de outro lead (de outra loja) tambem nao vale
    outra_loja, _ = await _lead(session)
    await _evento(session, outra_loja, outro, DESDE + timedelta(minutes=5), avisou=True)
    assert not await LeituraAvisoForaDoHorarioSql(session).ja_avisou_desde(loja, lead, DESDE)
