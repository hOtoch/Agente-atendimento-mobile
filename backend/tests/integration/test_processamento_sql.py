"""`RepositorioProcessamentoSql.registrar_saida` grava a versao do perfil (EQ-326, spec 045)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.config import RepositorioLojasSql
from app.adapters.outbound.db.conversas import RepositorioConversasSql
from app.adapters.outbound.db.models import Mensagem
from app.adapters.outbound.db.perfil_atendimento import RepositorioPerfisSql
from app.adapters.outbound.db.processamento import RepositorioProcessamentoSql
from app.application.canal import Canal, MensagemEntrada, MensagemSaida, TipoMensagem
from app.domain.perfil_atendimento import NovaVersao, SituacaoPerfil
from tests.contract.contrato_repositorio_perfis import RESPOSTAS

pytestmark = pytest.mark.integration


async def _conversa(session: AsyncSession) -> tuple[UUID, UUID]:
    loja = await RepositorioLojasSql(session).criar("Loja")
    _, conversa_id = await RepositorioConversasSql(session).obter_ou_criar(
        loja, Canal.WEBCHAT, "s1"
    )
    return loja, conversa_id


def _saida(loja: UUID, versao: UUID | None) -> MensagemSaida:
    return MensagemSaida(
        loja_id=loja,
        canal=Canal.WEBCHAT,
        destinatario="s1",
        tipo=TipoMensagem.TEXTO,
        texto="Oi!",
        midia_url=None,
        perfil_versao_id=versao,
    )


async def _gravada(session: AsyncSession, conversa_id: UUID) -> Mensagem:
    session.expire_all()
    return (
        await session.execute(select(Mensagem).where(Mensagem.conversa_id == conversa_id))
    ).scalar_one()


async def test_registrar_saida_grava_perfil_versao_id(session: AsyncSession) -> None:
    loja, conversa_id = await _conversa(session)
    versao = await RepositorioPerfisSql(session).criar_versao(
        loja,
        NovaVersao(
            respostas=RESPOSTAS,
            situacao=SituacaoPerfil.APROVADO,
            aprovado_em=datetime.now(UTC),
        ),
    )

    await RepositorioProcessamentoSql(session).registrar_saida(conversa_id, _saida(loja, versao.id))

    gravada = await _gravada(session, conversa_id)
    assert gravada.autor == "ia"
    assert gravada.perfil_versao_id == versao.id


async def test_registrar_saida_sem_perfil_grava_nulo(session: AsyncSession) -> None:
    loja, conversa_id = await _conversa(session)

    await RepositorioProcessamentoSql(session).registrar_saida(conversa_id, _saida(loja, None))

    assert (await _gravada(session, conversa_id)).perfil_versao_id is None


async def test_mensagem_do_vendedor_continua_sem_versao(session: AsyncSession) -> None:
    loja, conversa_id = await _conversa(session)

    await RepositorioConversasSql(session).registrar_saida_vendedor(
        conversa_id,
        loja_id=loja,
        canal=Canal.WEBCHAT,
        id_externo="ext-1",
        tipo=TipoMensagem.TEXTO,
        texto="Posso ajudar?",
        midia_url=None,
    )

    gravada = await _gravada(session, conversa_id)
    assert gravada.autor == "vendedor"
    assert gravada.perfil_versao_id is None


# --- conversa_ja_respondida (EQ-441): a abertura so na 1a resposta de verdade -----------------


async def _entrada(session: AsyncSession, loja: UUID, conversa_id: UUID) -> None:
    await RepositorioConversasSql(session).registrar_entrada(
        conversa_id,
        MensagemEntrada(
            loja_id=loja,
            canal=Canal.WEBCHAT,
            id_externo="in-1",
            remetente="s1",
            tipo=TipoMensagem.TEXTO,
            texto="oi",
            midia_url=None,
            recebida_em=datetime.now(UTC),
        ),
    )


async def test_conversa_nova_ou_so_com_entrada_nao_foi_respondida(session: AsyncSession) -> None:
    loja, conversa_id = await _conversa(session)
    repo = RepositorioProcessamentoSql(session)
    assert await repo.conversa_ja_respondida(conversa_id) is False
    await _entrada(session, loja, conversa_id)
    assert await repo.conversa_ja_respondida(conversa_id) is False


async def test_saida_da_ia_conta_como_resposta(session: AsyncSession) -> None:
    loja, conversa_id = await _conversa(session)
    repo = RepositorioProcessamentoSql(session)
    await _entrada(session, loja, conversa_id)
    await repo.registrar_saida(conversa_id, _saida(loja, None))
    assert await repo.conversa_ja_respondida(conversa_id) is True


async def test_saida_do_vendedor_conta_como_resposta(session: AsyncSession) -> None:
    """Conversa so atendida pelo vendedor e depois devolvida a IA: a abertura nao sai no meio."""
    loja, conversa_id = await _conversa(session)
    await _entrada(session, loja, conversa_id)
    await RepositorioConversasSql(session).registrar_saida_vendedor(
        conversa_id,
        loja_id=loja,
        canal=Canal.WEBCHAT,
        id_externo="ext-1",
        tipo=TipoMensagem.TEXTO,
        texto="Posso ajudar?",
        midia_url=None,
    )
    assert await RepositorioProcessamentoSql(session).conversa_ja_respondida(conversa_id) is True


async def test_resposta_de_outra_conversa_nao_conta(session: AsyncSession) -> None:
    loja, conversa_id = await _conversa(session)
    _, outra = await RepositorioConversasSql(session).obter_ou_criar(loja, Canal.WEBCHAT, "s2")
    await RepositorioProcessamentoSql(session).registrar_saida(outra, _saida(loja, None))
    assert await RepositorioProcessamentoSql(session).conversa_ja_respondida(conversa_id) is False
