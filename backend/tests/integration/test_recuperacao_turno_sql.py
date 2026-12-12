"""Recuperacao da mensagem sem resposta com Postgres real (spec 031, SCRUM-172)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.conversas import RepositorioConversasSql
from app.adapters.outbound.db.models import Mensagem
from app.adapters.outbound.db.processamento import RepositorioProcessamentoSql
from app.adapters.outbound.db.recuperacao_turno import RecuperacaoTurnoSql
from app.adapters.outbound.db.session import criar_engine, criar_session_factory
from app.adapters.outbound.db.transcricao import RepositorioTranscricaoSql
from app.application.agente.transcricao import CursorEntrada
from app.application.canal import Canal, MensagemEntrada, MensagemSaida, TipoMensagem
from app.infra.seed import LOJA_DEMO_ID, semear

pytestmark = pytest.mark.integration


@pytest.fixture
async def factory(db_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = criar_engine(db_url)
    try:
        yield criar_session_factory(engine)
    finally:
        await engine.dispose()


async def _conversa(session: AsyncSession) -> tuple[UUID, UUID]:
    return await RepositorioConversasSql(session).obter_ou_criar(LOJA_DEMO_ID, Canal.WEBCHAT, "s1")


async def _entrada(
    session: AsyncSession, conversa_id: UUID, texto: str, id_externo: str | None = None
) -> UUID:
    id_externo = id_externo or uuid4().hex
    await RepositorioConversasSql(session).registrar_entrada(
        conversa_id,
        MensagemEntrada(
            LOJA_DEMO_ID, Canal.WEBCHAT, id_externo, "s1", TipoMensagem.TEXTO, texto, None,
            datetime.now(UTC),
        ),
    )  # fmt: skip
    return (
        await session.execute(select(Mensagem.id).where(Mensagem.id_externo == id_externo))
    ).scalar_one()


async def _saida(session: AsyncSession, conversa_id: UUID, texto: str) -> None:
    await RepositorioProcessamentoSql(session).registrar_saida(
        conversa_id,
        MensagemSaida(LOJA_DEMO_ID, Canal.WEBCHAT, "s1", TipoMensagem.TEXTO, texto, None),
    )


async def _cursor(session: AsyncSession, conversa_id: UUID) -> CursorEntrada | None:
    return await RepositorioTranscricaoSql(session).consumido_ate(conversa_id)


async def test_sem_resposta_pega_a_primeira_entrada_depois_da_ultima_saida(
    db_url: str, session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    await semear(db_url)
    _, conversa = await _conversa(session)
    dados = RecuperacaoTurnoSql(factory)
    assert await dados.sem_resposta(conversa) is None  # sem entrada

    velha = await _entrada(session, conversa, "oi")
    await _saida(session, conversa, "Oi!")
    assert await dados.sem_resposta(conversa) is None  # respondida

    primeira = await _entrada(session, conversa, "quero um iphone")
    ultima = await _entrada(session, conversa, "de 128")
    pendente = await dados.sem_resposta(conversa)
    assert pendente is not None
    assert pendente.mensagem_id == ultima
    assert pendente.primeira.id == primeira != velha

    await _saida(session, conversa, "Temos sim")
    assert await dados.sem_resposta(conversa) is None


async def test_rebobinar_so_volta_o_cursor(
    db_url: str, session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    await semear(db_url)
    _, conversa = await _conversa(session)
    dados = RecuperacaoTurnoSql(factory)
    transcricao = RepositorioTranscricaoSql(session)
    await _entrada(session, conversa, "oi")
    await _entrada(session, conversa, "quero um iphone")
    repo = RepositorioProcessamentoSql(session)
    primeira, segunda = await repo.entradas_novas(conversa, None)

    await dados.rebobinar(conversa, segunda.cursor)  # sem cursor: nada a voltar
    assert await _cursor(session, conversa) is None

    await transcricao.marcar_consumidas(conversa, segunda.cursor)
    await dados.rebobinar(conversa, segunda.cursor)
    assert [
        e.id for e in await repo.entradas_novas(conversa, await _cursor(session, conversa))
    ] == [segunda.id]

    antes = await _cursor(session, conversa)
    await dados.rebobinar(conversa, segunda.cursor)  # cursor ja antes dela: nao mexe
    assert await _cursor(session, conversa) == antes

    await dados.rebobinar(conversa, primeira.cursor)  # volta mais
    assert [
        e.id for e in await repo.entradas_novas(conversa, await _cursor(session, conversa))
    ] == [
        primeira.id,
        segunda.id,
    ]


async def test_registrar_falha_conta_por_mensagem(
    db_url: str, session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    await semear(db_url)
    _, conversa = await _conversa(session)
    dados = RecuperacaoTurnoSql(factory)
    m1, m2 = uuid4(), uuid4()
    assert await dados.registrar_falha(conversa, m1, "tempo") == 1
    assert await dados.registrar_falha(conversa, m2, "erro") == 1  # outra mensagem
    assert await dados.registrar_falha(conversa, m1, "sem_resposta") == 2


async def test_entrada_pendente_olha_o_cursor(
    db_url: str, session: AsyncSession, factory: async_sessionmaker[AsyncSession]
) -> None:
    await semear(db_url)
    _, conversa = await _conversa(session)
    dados = RecuperacaoTurnoSql(factory)
    assert not await dados.entrada_pendente(conversa, Canal.WEBCHAT, "nao-existe")

    await _entrada(session, conversa, "oi", id_externo="m1")
    await _entrada(session, conversa, "e ai", id_externo="m2")
    assert await dados.entrada_pendente(conversa, Canal.WEBCHAT, "m1")  # sem cursor: pendente

    primeira, segunda = await RepositorioProcessamentoSql(session).entradas_novas(conversa, None)
    await RepositorioTranscricaoSql(session).marcar_consumidas(conversa, primeira.cursor)
    assert not await dados.entrada_pendente(conversa, Canal.WEBCHAT, "m1")  # atendida
    assert await dados.entrada_pendente(conversa, Canal.WEBCHAT, "m2")  # depois do cursor
    assert segunda.id  # (a segunda segue sem atender)
