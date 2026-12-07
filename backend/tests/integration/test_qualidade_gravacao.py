"""Gravacao SQL da qualidade (spec 013, T3): refazer o dia, marcacao, limpeza e mediana."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.models import (
    Loja,
    QualidadeConversaRow,
    QualidadeDiaRow,
    QualidadeViolacaoRow,
    UsuarioRow,
)
from app.adapters.outbound.db.qualidade_gravacao import GravacaoQualidadeSql
from app.application.qualidade.analisar import Trecho
from app.domain.qualidade.modelos import (
    ConversaAnalisada,
    Metrica,
    ResultadoConversa,
    Violacao,
)

pytestmark = pytest.mark.integration

DIA = date(2026, 12, 6)


def _factory(session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(session.bind, expire_on_commit=False)


async def _loja(session: AsyncSession) -> UUID:
    loja = Loja(nome="Loja")
    session.add(loja)
    await session.commit()
    return loja.id


def _resultado(
    loja_id: UUID,
    conversa_id: UUID,
    *violacoes: tuple[str, int],
    modelo: str | None = "gpt-6-luna",
    custo: str | None = "0.05",
    dia: date = DIA,
) -> ResultadoConversa:
    conversa = ConversaAnalisada(
        loja_id=loja_id,
        lead_id=uuid4(),
        conversa_id=conversa_id,
        dia=dia,
        turnos=(),
        teto_desconto=Decimal(0),
        oportunidade_max=Decimal(0),
        nomes_do_cliente=(),
    )
    return ResultadoConversa(
        conversa=conversa,
        violacoes=tuple(Violacao(Metrica.FALA_FIEL, c, t, f"motivo {c}") for c, t in violacoes),
        custo_usd=None if custo is None else Decimal(custo),
        modelo=modelo,
        custo_sem_base=False,
    )


def _trecho(texto: str = "x") -> Trecho:
    return Trecho(cliente=(texto,), resposta_anterior=None, respostas=("r",), ferramentas=())


async def test_grava_o_dia_com_conversas_violacoes_trecho_e_o_registro_do_dia(
    session: AsyncSession,
) -> None:
    loja = await _loja(session)
    conversa = uuid4()
    gravacao = GravacaoQualidadeSql(_factory(session))

    await gravacao.gravar_dia(
        DIA,
        [_resultado(loja, conversa, ("acao_fantasma", 2)), _resultado(loja, uuid4())],
        {(conversa, 2): _trecho("oi")},
    )

    conversas = (await session.execute(select(QualidadeConversaRow))).scalars().all()
    assert len(conversas) == 2
    c = next(c for c in conversas if c.conversa_id == conversa)
    assert (c.dia, c.loja_id, c.modelo, c.custo_usd, c.custo_sem_base) == (
        DIA,
        loja,
        "gpt-6-luna",
        Decimal("0.05"),
        False,
    )
    (v,) = (await session.execute(select(QualidadeViolacaoRow))).scalars().all()
    assert (v.resultado_id, v.metrica, v.checagem, v.turno_indice, v.motivo) == (
        c.id,
        "fala_fiel",
        "acao_fantasma",
        2,
        "motivo acao_fantasma",
    )
    assert v.trecho == {
        "cliente": ["oi"],
        "resposta_anterior": None,
        "respostas": ["r"],
        "ferramentas": [],
    }
    assert v.nao_e_erro_por is None and v.nao_e_erro_em is None
    dia = (await session.execute(select(QualidadeDiaRow))).scalar_one()
    assert dia.dia == DIA and dia.conversas == 2 and dia.analisado_em is not None


async def test_regravar_dia_mantem_marcacao(session: AsyncSession) -> None:
    loja = await _loja(session)
    usuario = UsuarioRow(loja_id=loja, email="eq@x.com", senha_hash="h", equipe=True)
    session.add(usuario)
    await session.commit()
    usuario_id = usuario.id
    conversa = uuid4()
    gravacao = GravacaoQualidadeSql(_factory(session))
    resultados = [_resultado(loja, conversa, ("acao_fantasma", 2), ("valor_sem_origem", 2))]
    await gravacao.gravar_dia(DIA, resultados, {(conversa, 2): _trecho()})
    marcada = (
        await session.execute(
            select(QualidadeViolacaoRow).where(QualidadeViolacaoRow.checagem == "acao_fantasma")
        )
    ).scalar_one()
    em = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
    await session.execute(
        update(QualidadeViolacaoRow)
        .where(QualidadeViolacaoRow.id == marcada.id)
        .values(nao_e_erro_por=usuario.id, nao_e_erro_em=em)
    )
    await session.commit()

    # refaz o dia: mesma conversa, uma violacao some e outra nova aparece
    await gravacao.gravar_dia(
        DIA,
        [_resultado(loja, conversa, ("acao_fantasma", 2), ("loop_de_ferramenta", 3))],
        {(conversa, 2): _trecho("novo"), (conversa, 3): _trecho()},
    )

    session.expire_all()
    assert (
        await session.execute(select(func.count()).select_from(QualidadeConversaRow))
    ).scalar_one() == 1
    violacoes = {
        v.checagem: v for v in (await session.execute(select(QualidadeViolacaoRow))).scalars()
    }
    assert set(violacoes) == {"acao_fantasma", "loop_de_ferramenta"}
    assert violacoes["acao_fantasma"].nao_e_erro_por == usuario_id
    assert violacoes["acao_fantasma"].nao_e_erro_em == em
    assert violacoes["acao_fantasma"].trecho["cliente"] == ["novo"]
    assert violacoes["loop_de_ferramenta"].nao_e_erro_por is None
    assert (
        await session.execute(select(func.count()).select_from(QualidadeDiaRow))
    ).scalar_one() == 1


async def test_regravar_so_substitui_o_dia_pedido(session: AsyncSession) -> None:
    loja = await _loja(session)
    gravacao = GravacaoQualidadeSql(_factory(session))
    ontem = DIA - timedelta(days=1)
    await gravacao.gravar_dia(ontem, [_resultado(loja, uuid4(), dia=ontem)], {})
    await gravacao.gravar_dia(DIA, [_resultado(loja, uuid4())], {})

    await gravacao.gravar_dia(DIA, [], {})

    dias = {d.dia: d.conversas for d in (await session.execute(select(QualidadeDiaRow))).scalars()}
    assert dias == {ontem: 1, DIA: 0}
    assert (
        await session.execute(select(func.count()).select_from(QualidadeConversaRow))
    ).scalar_one() == 1


async def test_limpeza_90_dias(session: AsyncSession) -> None:
    loja = await _loja(session)
    gravacao = GravacaoQualidadeSql(_factory(session))
    hoje = date(2026, 12, 7)
    velho, limite, recente = (
        hoje - timedelta(days=91),
        hoje - timedelta(days=90),
        hoje - timedelta(days=89),
    )
    for dia in (velho, limite, recente):
        conversa = uuid4()
        await gravacao.gravar_dia(
            dia,
            [_resultado(loja, conversa, ("acao_fantasma", 0), dia=dia)],
            {(conversa, 0): _trecho()},
        )

    apagadas = await gravacao.apagar_anteriores_a(hoje - timedelta(days=90))

    assert apagadas == 1
    session.expire_all()
    assert {c.dia for c in (await session.execute(select(QualidadeConversaRow))).scalars()} == {
        limite,
        recente,
    }
    assert (
        await session.execute(select(func.count()).select_from(QualidadeViolacaoRow))
    ).scalar_one() == 2
    assert {d.dia for d in (await session.execute(select(QualidadeDiaRow))).scalars()} == {
        limite,
        recente,
    }


async def _historico(
    gravacao: GravacaoQualidadeSql, loja: UUID, dia: date, modelo: str, n: int, custo: str
) -> None:
    await gravacao.gravar_dia(
        dia, [_resultado(loja, uuid4(), modelo=modelo, custo=custo, dia=dia) for _ in range(n)], {}
    )


async def test_mediana_custo_minimo_20(session: AsyncSession) -> None:
    loja = await _loja(session)
    gravacao = GravacaoQualidadeSql(_factory(session))
    antes = DIA - timedelta(days=5)
    await _historico(gravacao, loja, antes, "gpt-6-luna", 19, "0.10")

    assert await gravacao.mediana_custo("gpt-6-luna", DIA, 30, 20) is None

    await _historico(gravacao, loja, antes - timedelta(days=1), "gpt-6-luna", 1, "0.30")
    # 20 conversas: 19 de 0.10 e 1 de 0.30 -> mediana 0.10
    assert await gravacao.mediana_custo("gpt-6-luna", DIA, 30, 20) == Decimal("0.10")


async def test_mediana_custo_so_do_modelo_da_janela_e_com_custo(session: AsyncSession) -> None:
    loja = await _loja(session)
    gravacao = GravacaoQualidadeSql(_factory(session))
    await _historico(gravacao, loja, DIA - timedelta(days=3), "gpt-6-luna", 10, "0.10")
    await _historico(gravacao, loja, DIA - timedelta(days=4), "gpt-6-luna", 10, "0.20")
    # fora: o proprio dia, depois do dia, mais de 30 dias antes, outro modelo, sem custo
    await _historico(gravacao, loja, DIA, "gpt-6-luna", 5, "9.00")
    await _historico(gravacao, loja, DIA + timedelta(days=1), "gpt-6-luna", 5, "9.00")
    await _historico(gravacao, loja, DIA - timedelta(days=31), "gpt-6-luna", 5, "9.00")
    await _historico(gravacao, loja, DIA - timedelta(days=2), "outro-modelo", 30, "7.00")
    await gravacao.gravar_dia(
        DIA - timedelta(days=6),
        [_resultado(loja, uuid4(), custo=None, dia=DIA - timedelta(days=6)) for _ in range(5)],
        {},
    )

    # 10 x 0.10 e 10 x 0.20 -> mediana (0.10 + 0.20) / 2 = 0.15
    assert await gravacao.mediana_custo("gpt-6-luna", DIA, 30, 20) == Decimal("0.15")
    assert await gravacao.mediana_custo("gpt-6-luna", DIA, 30, 21) is None
    # a base e so do modelo pedido
    assert await gravacao.mediana_custo("outro-modelo", DIA, 30, 20) == Decimal("7.00")
