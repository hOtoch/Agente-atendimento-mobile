"""RepositorioEvalSql contra Postgres real (spec 036, EQ-241)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from alembic import command
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.auth.usuarios import RepositorioUsuariosSql
from app.adapters.outbound.db.eval_curadoria import RepositorioEvalSql
from app.application.eval_curadoria import ItemEval, RodadaRecusada
from app.domain.eval_curadoria import (
    AlvoMarcacao,
    CriterioRubrica,
    DecisaoCaso,
    Gravidade,
    Marcacao,
    SituacaoCaso,
    SituacaoRodada,
)
from tests.integration.conftest import alembic_config, aplicar_migrations

pytestmark = pytest.mark.integration


async def _admin(s: AsyncSession, email: str = "equipe@x.com") -> UUID:
    adm = await RepositorioUsuariosSql(s).criar_admin(email, "h")
    await s.flush()
    return adm.id


def _item(item_id: str = "caso_a", *, tipo: str = "caso", aprovado: bool = True) -> ItemEval:
    return ItemEval(
        item_id=item_id,
        tipo=tipo,
        titulo=f"Titulo {item_id}",
        caso_hash="" if tipo == "fumaca" else "sha256:abc",
        gravidade="critico",
        situacao="aprovado" if aprovado else "reprovado",
        taxa=Decimal("0.667"),
        caso={"historico": [{"autor": "cliente", "texto": "oi"}]},
        tentativas=[{"tentativa": 1, "juiz": {"criterios": [{"id": "k1", "motivo": "ok"}]}}],
        aprovado=aprovado,
    )


async def test_criar_rodada_nasce_na_fila_com_quem_disparou(session: AsyncSession) -> None:
    repo = RepositorioEvalSql(session)
    admin = await _admin(session)

    rodada = await repo.criar_rodada(admin, None)

    assert rodada.situacao is SituacaoRodada.NA_FILA
    assert rodada.disparada_por == admin and rodada.disparada_por_nome == "equipe@x.com"
    assert rodada.total_itens is None and rodada.itens_concluidos == 0 and rodada.aprovados == 0
    assert rodada.custo_usd == Decimal(0) and rodada.conta_no_limite is True
    assert rodada.modelos == {} and rodada.avisos == ()
    assert rodada.iniciada_em is None and rodada.concluida_em is None
    assert await repo.em_andamento() is True
    assert (await repo.rodada(rodada.id)) == rodada


async def test_indice_uma_em_andamento(session: AsyncSession) -> None:
    repo = RepositorioEvalSql(session)
    admin = await _admin(session)
    primeira = await repo.criar_rodada(admin, None)

    with pytest.raises(RodadaRecusada) as erro:
        await repo.criar_rodada(admin, None)
    assert erro.value.motivo == "em_andamento"
    # a sessao continua utilizavel (o conflito rodou num savepoint)
    await repo.atualizar_rodada(primeira.id, situacao=SituacaoRodada.RODANDO)
    with pytest.raises(RodadaRecusada):
        await repo.criar_rodada(admin, None)

    await repo.atualizar_rodada(primeira.id, situacao=SituacaoRodada.CONCLUIDA)
    segunda = await repo.criar_rodada(admin, None)
    assert segunda.id != primeira.id


async def test_indice_vale_entre_sessoes_simultaneas(db_url: str) -> None:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        admin = await _admin(s)
        await s.commit()

    async def tentar() -> str:
        async with factory() as s:
            try:
                await RepositorioEvalSql(s).criar_rodada(admin, None)
                await s.commit()
            except RodadaRecusada as erro:
                return erro.motivo
            return "criada"

    try:
        resultados = await asyncio.gather(tentar(), tentar())
    finally:
        await engine.dispose()
    assert sorted(resultados) == ["criada", "em_andamento"]


async def test_atualizar_rodada_grava_os_campos_do_contrato(session: AsyncSession) -> None:
    repo = RepositorioEvalSql(session)
    rodada = await repo.criar_rodada(await _admin(session), None)
    inicio = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)

    await repo.atualizar_rodada(
        rodada.id,
        situacao=SituacaoRodada.PARCIAL,
        motivo="teto",
        modelos={"agente": "m1", "juiz": "m2"},
        total_itens=50,
        itens_concluidos=30,
        aprovados=25,
        custo_usd=Decimal("0.987654"),
        conta_no_limite=False,
        avisos=("aviso um", "aviso dois"),
        iniciada_em=inicio,
        concluida_em=inicio + timedelta(minutes=20),
    )

    lida = await repo.rodada(rodada.id)
    assert lida is not None
    assert lida.situacao is SituacaoRodada.PARCIAL and lida.motivo == "teto"
    assert lida.modelos == {"agente": "m1", "juiz": "m2"}
    assert (lida.total_itens, lida.itens_concluidos, lida.aprovados) == (50, 30, 25)
    assert lida.custo_usd == Decimal("0.987654") and lida.conta_no_limite is False
    assert lida.avisos == ("aviso um", "aviso dois")
    assert lida.iniciada_em == inicio and lida.concluida_em == inicio + timedelta(minutes=20)
    assert await repo.em_andamento() is False


async def test_atualizar_rodada_recusa_campo_desconhecido(session: AsyncSession) -> None:
    repo = RepositorioEvalSql(session)
    rodada = await repo.criar_rodada(await _admin(session), None)
    with pytest.raises(ValueError, match="id"):
        await repo.atualizar_rodada(rodada.id, id=UUID(int=1))


async def test_rodada_inexistente_e_none(session: AsyncSession) -> None:
    repo = RepositorioEvalSql(session)
    assert await repo.rodada(UUID(int=7)) is None
    assert await repo.item(UUID(int=7), "x") is None
    assert await repo.ultima_rodada_concluida() is None


async def test_listas_de_rodadas(session: AsyncSession) -> None:
    repo = RepositorioEvalSql(session)
    admin = await _admin(session)
    ids = []
    for _ in range(3):
        r = await repo.criar_rodada(admin, None)
        await repo.atualizar_rodada(r.id, situacao=SituacaoRodada.CONCLUIDA)
        ids.append(r.id)
        await session.flush()

    assert [r.id for r in await repo.rodadas()] == ids[::-1]  # mais recentes primeiro
    assert len(await repo.rodadas(limite=2)) == 2
    futuro = datetime.now(UTC) + timedelta(hours=1)
    assert await repo.rodadas_desde(futuro) == []
    assert len(await repo.rodadas_desde(datetime.now(UTC) - timedelta(hours=1))) == 3


async def test_ultima_rodada_concluida_ignora_falha_e_andamento(session: AsyncSession) -> None:
    repo = RepositorioEvalSql(session)
    admin = await _admin(session)
    concluida = await repo.criar_rodada(admin, None)
    await repo.atualizar_rodada(
        concluida.id,
        situacao=SituacaoRodada.CONCLUIDA,
        concluida_em=datetime(2026, 12, 1, tzinfo=UTC),
    )
    parcial = await repo.criar_rodada(admin, None)
    await repo.atualizar_rodada(
        parcial.id, situacao=SituacaoRodada.PARCIAL, concluida_em=datetime(2026, 12, 2, tzinfo=UTC)
    )
    falhou = await repo.criar_rodada(admin, None)
    await repo.atualizar_rodada(
        falhou.id, situacao=SituacaoRodada.FALHOU, concluida_em=datetime(2026, 12, 3, tzinfo=UTC)
    )
    await repo.criar_rodada(admin, None)  # na fila

    ultima = await repo.ultima_rodada_concluida()

    assert ultima is not None and ultima.id == parcial.id


async def test_itens_gravar_ler_e_regravar(session: AsyncSession) -> None:
    repo = RepositorioEvalSql(session)
    rodada = await repo.criar_rodada(await _admin(session), None)

    await repo.gravar_item(rodada.id, _item("b"))
    await repo.gravar_item(rodada.id, _item("a"))
    await repo.gravar_item(rodada.id, _item("fumaca_1", tipo="fumaca"))
    await repo.gravar_item(rodada.id, _item("b", aprovado=False))  # regravar nao duplica

    itens = await repo.itens(rodada.id)
    assert [i.item_id for i in itens] == ["a", "b", "fumaca_1"]
    b = await repo.item(rodada.id, "b")
    assert b is not None and b.aprovado is False and b.situacao == "reprovado"
    assert b.taxa == Decimal("0.667") and b.caso_hash == "sha256:abc"
    assert b.caso == {"historico": [{"autor": "cliente", "texto": "oi"}]}
    assert b.tentativas[0]["juiz"]["criterios"][0]["id"] == "k1"
    assert (await repo.item(rodada.id, "fumaca_1")).tipo == "fumaca"  # type: ignore[union-attr]
    assert await repo.item(rodada.id, "nao_existe") is None


async def test_marcacoes_upsert_ultima_vale_e_guarda_o_admin(session: AsyncSession) -> None:
    repo = RepositorioEvalSql(session)
    ana = await _admin(session, "ana@x.com")
    beto = await _admin(session, "beto@x.com")
    rodada = await repo.criar_rodada(ana, None)
    k1 = Marcacao("a", 1, AlvoMarcacao.CRITERIO, "k1", True)
    ck = Marcacao("a", 1, AlvoMarcacao.CHECAGEM, "tem_preco", True)

    await repo.gravar_marcacoes(rodada.id, [k1, ck], ana)
    await repo.gravar_marcacoes(
        rodada.id, [Marcacao("a", 1, AlvoMarcacao.CRITERIO, "k1", False, "nao concordo")], beto
    )

    gravadas = await repo.marcacoes(rodada.id)
    assert len(gravadas) == 2
    por_alvo = {g.marcacao.alvo_id: g for g in gravadas}
    assert por_alvo["k1"].marcacao.concorda is False
    assert por_alvo["k1"].marcacao.comentario == "nao concordo"
    assert por_alvo["k1"].admin_id == beto and por_alvo["k1"].admin_nome == "beto@x.com"
    assert por_alvo["tem_preco"].admin_nome == "ana@x.com"
    assert por_alvo["tem_preco"].marcacao.alvo is AlvoMarcacao.CHECAGEM
    assert por_alvo["k1"].marcada_em is not None


async def test_marcacoes_repetidas_no_mesmo_pedido_vale_a_ultima(session: AsyncSession) -> None:
    repo = RepositorioEvalSql(session)
    admin = await _admin(session)
    rodada = await repo.criar_rodada(admin, None)

    await repo.gravar_marcacoes(
        rodada.id,
        [
            Marcacao("a", 1, AlvoMarcacao.CRITERIO, "k1", True),
            Marcacao("a", 1, AlvoMarcacao.CRITERIO, "k1", False),
        ],
        admin,
    )

    [g] = await repo.marcacoes(rodada.id)
    assert g.marcacao.concorda is False


async def test_decisoes_upsert_e_rubrica(session: AsyncSession) -> None:
    repo = RepositorioEvalSql(session)
    ana = await _admin(session, "ana@x.com")
    beto = await _admin(session, "beto@x.com")
    assert await repo.decisoes() == {}

    await repo.gravar_decisao(
        DecisaoCaso("caso_a", "sha256:1", SituacaoCaso.APROVADO, Gravidade.CRITICO, None), ana
    )
    ajustar = DecisaoCaso(
        "caso_a",
        "sha256:2",
        SituacaoCaso.AJUSTAR,
        Gravidade.DESEJAVEL,
        (CriterioRubrica("k1", "nova"), CriterioRubrica("k2", "outra")),
        "falta contexto",
    )
    await repo.gravar_decisao(ajustar, beto)
    await repo.gravar_decisao(
        DecisaoCaso("caso_b", "sha256:3", SituacaoCaso.ARQUIVADO, Gravidade.CRITICO, None), ana
    )

    decisoes = await repo.decisoes()
    assert set(decisoes) == {"caso_a", "caso_b"}
    assert decisoes["caso_a"] == ajustar
    assert decisoes["caso_b"].rubrica is None


async def test_migration_0026_sobe_e_desce(db_url: str) -> None:
    quatro = {"eval_rodadas", "eval_itens", "eval_marcacoes", "eval_decisoes_caso"}
    engine = create_async_engine(db_url)
    try:
        await aplicar_migrations(db_url)
        async with engine.connect() as conn:
            assert quatro <= await conn.run_sync(lambda c: set(inspect(c).get_table_names()))

            def _descer(sync_conn) -> None:  # type: ignore[no-untyped-def]
                cfg = alembic_config(db_url)
                cfg.attributes["connection"] = sync_conn
                command.downgrade(cfg, "0025")

            await conn.run_sync(_descer)
            await conn.commit()
        async with engine.connect() as conn:
            assert not quatro & await conn.run_sync(lambda c: set(inspect(c).get_table_names()))
    finally:
        await engine.dispose()
