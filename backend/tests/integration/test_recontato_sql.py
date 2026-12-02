"""Recontato com Postgres real: datas do estado, evento `recontato` e envio de ponta a ponta."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.followup import RepositorioFollowupSql
from app.adapters.outbound.db.models import Evento
from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.domain.ficha import Ficha
from app.domain.kanban import Etapa
from tests.integration.test_followup_sql import AGORA, CanalFalso, _lead, _loja, _rodar

pytestmark = pytest.mark.integration

HOJE = date(2026, 11, 20)  # AGORA em Sao Paulo


async def _salvar_estado(session: AsyncSession, loja_id, lead_id, estado) -> None:  # type: ignore[no-untyped-def]
    from app.adapters.outbound.db.atendimento import RepositorioAtendimentoSql

    await RepositorioAtendimentoSql(session).salvar(loja_id, lead_id, estado)


async def test_candidato_traz_as_datas_do_estado_e_o_ultimo_recontato(
    session: AsyncSession,
) -> None:
    loja = await _loja(session)
    lead_id, _ = await _lead(session, loja, parado_h=30)
    await _salvar_estado(
        session,
        loja,
        lead_id,
        EstadoAtendimento(
            ficha=Ficha.vazia().com(data_prevista_compra=HOJE + timedelta(days=30)),
            data_retorno=HOJE + timedelta(days=5),
            motivo_retorno="compra_futura",
        ),
    )
    factory = async_sessionmaker(session.bind, expire_on_commit=False)
    async with factory() as s:
        (c,) = await RepositorioFollowupSql(s).listar_candidatos(
            loja, [Etapa.INTERESSE_QUALIFICADO], AGORA
        )
    assert c.data_retorno == HOJE + timedelta(days=5)
    assert c.data_prevista_compra == HOJE + timedelta(days=30)
    assert c.ultimo_recontato_em is None


async def test_lead_sem_estado_nao_tem_datas(session: AsyncSession) -> None:
    loja = await _loja(session)
    await _lead(session, loja, parado_h=30)
    factory = async_sessionmaker(session.bind, expire_on_commit=False)
    async with factory() as s:
        (c,) = await RepositorioFollowupSql(s).listar_candidatos(
            loja, [Etapa.INTERESSE_QUALIFICADO], AGORA
        )
    assert (c.data_retorno, c.data_prevista_compra) == (None, None)


async def test_recontato_do_dia_sai_uma_vez_e_grava_o_evento(session: AsyncSession) -> None:
    factory = async_sessionmaker(session.bind, expire_on_commit=False)
    loja = await _loja(session)
    lead_id, _ = await _lead(session, loja, parado_h=30)
    await _salvar_estado(
        session, loja, lead_id, EstadoAtendimento(data_retorno=HOJE, motivo_retorno="compra_futura")
    )
    canal = CanalFalso()
    llm = FakeLLM([RespostaRoteirizada(texto="Oi! Chegou a data que combinamos.")] * 3)

    assert await _rodar(factory, canal, llm) == 1
    assert [m.texto for m in canal.enviadas] == ["Oi! Chegou a data que combinamos."]
    assert await _rodar(factory, canal, llm) == 0  # mesma data: nao repete

    session.expire_all()
    eventos = (
        (await session.execute(select(Evento).where(Evento.lead_id == lead_id))).scalars().all()
    )
    (recontato,) = [e for e in eventos if e.tipo == "recontato"]
    assert recontato.criado_em == AGORA
    assert recontato.payload == {"data_retorno": HOJE.isoformat()}
    assert [e for e in eventos if e.tipo == "followup"] == []


async def test_retorno_futuro_segura_o_remarketing(session: AsyncSession) -> None:
    factory = async_sessionmaker(session.bind, expire_on_commit=False)
    loja = await _loja(session)
    lead_id, _ = await _lead(session, loja, parado_h=30)
    await _salvar_estado(
        session, loja, lead_id, EstadoAtendimento(data_retorno=HOJE + timedelta(days=9))
    )
    canal = CanalFalso()
    llm = FakeLLM([RespostaRoteirizada(texto="Oi!")] * 3)
    assert await _rodar(factory, canal, llm) == 0
    assert canal.enviadas == []
