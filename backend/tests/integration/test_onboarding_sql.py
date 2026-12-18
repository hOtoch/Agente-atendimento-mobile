"""RepositorioOnboardingSql e SituacaoLojasSql contra Postgres real."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.auth.usuarios import RepositorioUsuariosSql
from app.adapters.outbound.db.config import RepositorioLojasSql
from app.adapters.outbound.db.onboarding import RepositorioOnboardingSql, SituacaoLojasSql
from app.application.onboarding.portas import SituacaoAtual
from app.domain.onboarding import (
    CanalAtendimento,
    Condicao,
    Erp,
    FaixaAtendimentos,
    FaixaTicket,
    FaixaVendedores,
    Marca,
    Objetivo,
    RespostasNegocio,
    SituacaoAgente,
)

pytestmark = pytest.mark.integration

COMPLETAS = RespostasNegocio(
    atendimentos_mes=FaixaAtendimentos.DE_100_A_500,
    vendedores=FaixaVendedores.DE_2_A_5,
    condicao=Condicao.AMBOS,
    marcas=frozenset({Marca.APPLE, Marca.SAMSUNG}),
    aceita_troca=True,
    ticket_medio=FaixaTicket.DE_1500_A_3000,
    erp=Erp.OUTRO,
    erp_outro="Sistema X",
    canais=frozenset({CanalAtendimento.WHATSAPP}),
    objetivos=frozenset({Objetivo.QUALIFICAR, Objetivo.VENDER_TROCA}),
    desafio="Responder rapido",
)


async def test_obter_sem_linha_devolve_vazios(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja X")
    assert await RepositorioOnboardingSql(session).obter(loja) == RespostasNegocio()


async def test_salvar_negocio_ida_e_volta_com_enums_como_string(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja X")
    repo = RepositorioOnboardingSql(session)
    await repo.salvar_negocio(loja, COMPLETAS)
    await session.commit()
    session.expire_all()
    assert await repo.obter(loja) == COMPLETAS
    bruto = (
        await session.execute(
            text("SELECT respostas_negocio FROM onboarding_lojas WHERE loja_id = :l"), {"l": loja}
        )
    ).scalar_one()
    assert bruto["condicao"] == "ambos"
    assert bruto["atendimentos_mes"] == "de_100_a_500"
    assert sorted(bruto["marcas"]) == ["apple", "samsung"]
    assert bruto["aceita_troca"] is True


async def test_salvar_negocio_parcial_e_regravar(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja X")
    repo = RepositorioOnboardingSql(session)
    await repo.salvar_negocio(loja, RespostasNegocio(condicao=Condicao.NOVOS, aceita_troca=False))
    await repo.salvar_negocio(loja, RespostasNegocio(condicao=Condicao.SEMINOVOS))
    assert await repo.obter(loja) == RespostasNegocio(condicao=Condicao.SEMINOVOS)


async def test_abas_adiadas_gravadas_sao_ignoradas(session: AsyncSession) -> None:
    """Spec 061: a coluna `abas_adiadas` fica no banco, mas ninguem a le: a marca antiga some."""
    loja = await RepositorioLojasSql(session).criar("Loja X")
    repo = RepositorioOnboardingSql(session)
    await repo.salvar_negocio(loja, COMPLETAS)
    await session.execute(
        text("UPDATE onboarding_lojas SET abas_adiadas = CAST(:m AS jsonb) WHERE loja_id = :l"),
        {"l": loja, "m": '["taxas", "whatsapp"]'},
    )
    await session.commit()
    session.expire_all()
    assert await repo.obter(loja) == COMPLETAS
    # regravar o negocio nao apaga nem le a coluna antiga
    await repo.salvar_negocio(loja, RespostasNegocio(condicao=Condicao.NOVOS))
    assert await repo.obter(loja) == RespostasNegocio(condicao=Condicao.NOVOS)
    assert not hasattr(repo, "salvar_adiadas")


async def test_lojas_nao_se_misturam(session: AsyncSession) -> None:
    lojas = RepositorioLojasSql(session)
    a, b = await lojas.criar("A"), await lojas.criar("B")
    repo = RepositorioOnboardingSql(session)
    await repo.salvar_negocio(a, COMPLETAS)
    assert await repo.obter(b) == RespostasNegocio()


async def test_situacao_obter_definir_e_preservar_data(session: AsyncSession) -> None:
    lojas = RepositorioLojasSql(session)
    loja = await lojas.criar("Loja X")
    repo = SituacaoLojasSql(session)
    assert await repo.obter(loja) == SituacaoAtual(SituacaoAgente.AGUARDANDO_ONBOARDING, None)
    assert await repo.obter(__import__("uuid").uuid4()) is None

    quando = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    await repo.definir(loja, SituacaoAgente.AGUARDANDO_LIBERACAO, enviado_em=quando)
    assert await repo.obter(loja) == SituacaoAtual(SituacaoAgente.AGUARDANDO_LIBERACAO, quando)

    await repo.definir(loja, SituacaoAgente.LIBERADO)  # sem enviado_em: nao apaga a data
    assert await repo.obter(loja) == SituacaoAtual(SituacaoAgente.LIBERADO, quando)


async def test_pausa_da_ia_e_independente_da_situacao(session: AsyncSession) -> None:
    """Spec 044: `definir(situacao)` nao toca `ia_pausada`; `definir_pausa` nao toca a situacao."""
    loja = await RepositorioLojasSql(session).criar("Loja X")
    repo = SituacaoLojasSql(session)
    atual = await repo.obter(loja)
    assert atual is not None and atual.pausada is False

    await repo.definir_pausa(loja, True)
    await repo.definir(loja, SituacaoAgente.LIBERADO)
    await repo.definir(loja, SituacaoAgente.SUSPENSO)
    atual = await repo.obter(loja)
    assert atual is not None
    assert (atual.situacao, atual.pausada) == (SituacaoAgente.SUSPENSO, True)
    assert [r.ia_pausada for r in await repo.listar()] == [True]

    await repo.definir_pausa(loja, False)
    atual = await repo.obter(loja)
    assert atual is not None
    assert (atual.situacao, atual.pausada) == (SituacaoAgente.SUSPENSO, False)


async def test_listar_traz_email_do_dono_e_por_email(session: AsyncSession) -> None:
    lojas = RepositorioLojasSql(session)
    a, b = await lojas.criar("Beta"), await lojas.criar("Alfa")
    await RepositorioUsuariosSql(session).criar(a, "Dono@Beta.com", "h", senha_provisoria=False)
    repo = SituacaoLojasSql(session)
    await repo.definir(a, SituacaoAgente.LIBERADO)
    resumos = await repo.listar()
    assert [r.nome for r in resumos] == ["Alfa", "Beta"]
    alfa, beta = resumos
    assert alfa.email_dono is None and alfa.situacao is SituacaoAgente.AGUARDANDO_ONBOARDING
    assert beta.email_dono == "dono@beta.com" and beta.situacao is SituacaoAgente.LIBERADO
    assert beta.loja_id == a and alfa.loja_id == b

    assert await repo.por_email("  DONO@beta.com ") == a
    assert await repo.por_email("nao@existe.com") is None
