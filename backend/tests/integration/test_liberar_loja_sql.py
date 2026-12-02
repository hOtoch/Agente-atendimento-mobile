"""Script liberar_loja contra Postgres real (commit de verdade, listagem e `--ver`)."""

from __future__ import annotations

from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.config import RepositorioLojasSql
from app.adapters.outbound.db.models import UsuarioRow
from app.adapters.outbound.db.onboarding import RepositorioOnboardingSql, SituacaoLojasSql
from app.domain.onboarding import Erp, FaixaVendedores, RespostasNegocio, SituacaoAgente
from tests.unit.scripts.test_liberar_loja import carregar_liberar

pytestmark = pytest.mark.integration

liberar_loja = carregar_liberar()


async def _loja_com_dono(session: AsyncSession, nome: str, email: str) -> UUID:
    loja_id = await RepositorioLojasSql(session).criar(nome)
    session.add(UsuarioRow(loja_id=loja_id, email=email, senha_hash="x", senha_provisoria=False))
    await session.commit()
    return loja_id


async def _situacao(session: AsyncSession, loja_id: UUID) -> SituacaoAgente:
    session.expire_all()
    atual = await SituacaoLojasSql(session).obter(loja_id)
    assert atual is not None
    return atual[0]


async def test_liberar_forcando_persiste_no_banco(db_url: str, session: AsyncSession) -> None:
    loja = await _loja_com_dono(session, "Loja X", "dono@x.com")
    assert await _situacao(session, loja) is SituacaoAgente.AGUARDANDO_ONBOARDING

    codigo = await liberar_loja.executar(["--liberar", "--email", "Dono@X.com"], db_url)
    assert codigo == 2
    assert await _situacao(session, loja) is SituacaoAgente.AGUARDANDO_ONBOARDING

    codigo = await liberar_loja.executar(["--liberar", "--email", "dono@x.com", "--forcar"], db_url)
    assert codigo == 0
    assert await _situacao(session, loja) is SituacaoAgente.LIBERADO


async def test_suspender_persiste_no_banco(db_url: str, session: AsyncSession) -> None:
    loja = await _loja_com_dono(session, "Loja X", "dono@x.com")
    await SituacaoLojasSql(session).definir(loja, SituacaoAgente.LIBERADO)
    await session.commit()
    assert await liberar_loja.executar(["--suspender", "--email", "dono@x.com"], db_url) == 0
    assert await _situacao(session, loja) is SituacaoAgente.SUSPENSO


async def test_email_inexistente_sai_1(db_url: str, session: AsyncSession) -> None:
    await session.connection()  # garante migrations aplicadas
    assert await liberar_loja.executar(["--liberar", "--email", "ninguem@x.com"], db_url) == 1


async def test_listar_e_ver_contra_o_banco(
    db_url: str, session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    loja = await _loja_com_dono(session, "Loja X", "dono@x.com")
    await RepositorioOnboardingSql(session).salvar_negocio(
        loja,
        RespostasNegocio(vendedores=FaixaVendedores.DE_6_A_10, erp=Erp.MERCADO_PHONE),
    )
    await session.commit()

    assert await liberar_loja.executar(["--listar"], db_url) == 0
    saida = capsys.readouterr().out
    assert "Loja X" in saida and "dono@x.com" in saida and "Aguardando onboarding" in saida

    assert await liberar_loja.executar(["--ver", "--email", "dono@x.com"], db_url) == 0
    saida = capsys.readouterr().out
    assert "6 a 10" in saida and "Mercado Phone" in saida
