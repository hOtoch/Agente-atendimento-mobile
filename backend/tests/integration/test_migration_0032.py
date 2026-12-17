"""Migration 0032 (spec 047): `leads_vistos`, `leads.vendedor_atribuido_em` e o gatilho.

O gatilho grava a hora da atribuicao em todo caminho que muda `leads.vendedor_id`: distribuicao,
avisar sem transferir, assumir (`definir_dono`) e o SQL cru (rollback do CD / celular da loja).
"""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.db.distribuicao import AtribuicoesLeadSql
from app.adapters.outbound.db.painel import RepositorioPainelSql
from tests.integration.conftest import alembic_config, aplicar_migrations

pytestmark = pytest.mark.integration


async def _sql(url: str, sql: str, **params: object) -> list[dict[str, object]]:
    engine = create_async_engine(url)
    try:
        async with engine.begin() as conn:
            r = await conn.execute(text(sql), params)
            return [dict(m) for m in r.mappings()] if r.returns_rows else []
    finally:
        await engine.dispose()


async def _descer_para(url: str, revisao: str) -> None:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:

            def _rodar(sync_conn) -> None:  # type: ignore[no-untyped-def]
                cfg = alembic_config(url)
                cfg.attributes["connection"] = sync_conn
                command.downgrade(cfg, revisao)

            await conn.run_sync(_rodar)
            await conn.commit()
    finally:
        await engine.dispose()


async def _existe_coluna(url: str) -> bool:
    linhas = await _sql(
        url,
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name = 'leads' AND column_name = 'vendedor_atribuido_em'",
    )
    return bool(linhas)


async def _existe_tabela(url: str) -> bool:
    return bool(await _sql(url, "SELECT 1 FROM pg_tables WHERE tablename = 'leads_vistos'"))


async def _gatilhos(url: str) -> list[object]:
    linhas = await _sql(
        url, "SELECT tgname FROM pg_trigger WHERE tgrelid = 'leads'::regclass AND NOT tgisinternal"
    )
    return [r["tgname"] for r in linhas]


async def _loja(url: str) -> uuid.UUID:
    loja = uuid.uuid4()
    await _sql(url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Loja')", id=loja)
    return loja


async def _vendedor(url: str, loja: uuid.UUID, nome: str = "Ana") -> uuid.UUID:
    vendedor = uuid.uuid4()
    await _sql(
        url,
        "INSERT INTO vendedores (id, loja_id, nome) VALUES (:id, :loja, :nome)",
        id=vendedor,
        loja=loja,
        nome=nome,
    )
    return vendedor


async def _lead(
    url: str, loja: uuid.UUID, telefone: str = "1", vendedor: uuid.UUID | None = None
) -> uuid.UUID:
    lead = uuid.uuid4()
    await _sql(
        url,
        "INSERT INTO leads (id, loja_id, telefone, canal, vendedor_id) "
        "VALUES (:id, :loja, :tel, 'webchat', :v)",
        id=lead,
        loja=loja,
        tel=telefone,
        v=vendedor,
    )
    return lead


async def _atribuido_em(url: str, lead: uuid.UUID) -> datetime | None:
    linhas = await _sql(url, "SELECT vendedor_atribuido_em FROM leads WHERE id = :id", id=lead)
    valor = linhas[0]["vendedor_atribuido_em"]
    assert valor is None or isinstance(valor, datetime)
    return valor


async def test_sobe_e_desce_sem_perder_leads(db_url: str) -> None:
    await aplicar_migrations(db_url, "0031")
    assert not await _existe_coluna(db_url) and not await _existe_tabela(db_url)
    loja = await _loja(db_url)
    ana = await _vendedor(db_url, loja)
    antigo = await _lead(db_url, loja, vendedor=ana)

    await aplicar_migrations(db_url, "head")
    assert await _existe_coluna(db_url) and await _existe_tabela(db_url)
    assert "leads_atribuicao" in await _gatilhos(db_url)
    # sem backfill: a atribuicao de antes da spec fica sem hora (conta como vista)
    assert await _atribuido_em(db_url, antigo) is None

    await _descer_para(db_url, "0031")
    assert not await _existe_coluna(db_url) and not await _existe_tabela(db_url)
    assert await _gatilhos(db_url) == []
    assert len(await _sql(db_url, "SELECT 1 FROM leads")) == 1
    # e sobe de novo
    await aplicar_migrations(db_url, "head")
    assert await _existe_tabela(db_url)


async def test_gatilho_grava_a_hora_quando_o_vendedor_muda(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    loja = await _loja(db_url)
    ana, bia = await _vendedor(db_url, loja), await _vendedor(db_url, loja, "Bia")
    lead = await _lead(db_url, loja)
    assert await _atribuido_em(db_url, lead) is None  # nascer sem vendedor nao grava

    await _sql(db_url, "UPDATE leads SET vendedor_id = :v WHERE id = :id", v=ana, id=lead)
    primeira = await _atribuido_em(db_url, lead)
    assert primeira is not None and abs((datetime.now(UTC) - primeira).total_seconds()) < 60

    # mesmo vendedor de novo, ou outro campo: a hora nao anda
    await _sql(db_url, "UPDATE leads SET vendedor_id = :v WHERE id = :id", v=ana, id=lead)
    await _sql(db_url, "UPDATE leads SET dono = 'vendedor' WHERE id = :id", id=lead)
    assert await _atribuido_em(db_url, lead) == primeira

    # trocar de vendedor grava de novo
    await _sql(db_url, "SELECT pg_sleep(0.05)")
    await _sql(db_url, "UPDATE leads SET vendedor_id = :v WHERE id = :id", v=bia, id=lead)
    segunda = await _atribuido_em(db_url, lead)
    assert segunda is not None and segunda > primeira

    # limpar o vendedor (aguardando) nao apaga a ultima hora nem grava outra
    await _sql(db_url, "UPDATE leads SET vendedor_id = NULL WHERE id = :id", id=lead)
    assert await _atribuido_em(db_url, lead) == segunda


@pytest.fixture
async def sessao(db_url: str) -> AsyncIterator[AsyncSession]:
    await aplicar_migrations(db_url, "head")
    engine = create_async_engine(db_url)
    async with async_sessionmaker(engine, expire_on_commit=False)() as s:
        yield s
    await engine.dispose()


async def test_gatilho_anda_na_distribuicao_e_no_aviso_sem_transferir(
    db_url: str, sessao: AsyncSession
) -> None:
    loja = await _loja(db_url)
    ana = await _vendedor(db_url, loja)
    lead_a, lead_b = await _lead(db_url, loja, "1"), await _lead(db_url, loja, "2")

    repo = AtribuicoesLeadSql(sessao)
    await repo.atribuir(loja, lead_a, ana)  # distribuicao
    await repo.atribuir_sem_dono(loja, lead_b, ana)  # avisar sem transferir
    await sessao.commit()

    assert await _atribuido_em(db_url, lead_a) is not None
    assert await _atribuido_em(db_url, lead_b) is not None


async def test_gatilho_anda_no_assumir(db_url: str, sessao: AsyncSession) -> None:
    loja = await _loja(db_url)
    ana = await _vendedor(db_url, loja)
    lead = await _lead(db_url, loja)

    await RepositorioPainelSql(sessao).definir_dono(
        loja, lead, "vendedor", ana, {"dono": f"vendedor:{ana}", "vendedor_id": str(ana)}
    )

    assert await _atribuido_em(db_url, lead) is not None


async def test_devolver_para_a_ia_nao_mexe_na_hora_da_atribuicao(
    db_url: str, sessao: AsyncSession
) -> None:
    loja = await _loja(db_url)
    ana = await _vendedor(db_url, loja)
    lead = await _lead(db_url, loja)
    repo = RepositorioPainelSql(sessao)
    await repo.definir_dono(loja, lead, "vendedor", ana, {"dono": "vendedor"})
    antes = await _atribuido_em(db_url, lead)

    await repo.definir_dono(loja, lead, "ia", None, {"dono": "ia"})  # vendedor_id preservado

    assert await _atribuido_em(db_url, lead) == antes


async def test_leads_vistos_pk_composta_e_cascata(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    loja = await _loja(db_url)
    lead = await _lead(db_url, loja)
    usuario = uuid.uuid4()
    await _sql(
        db_url,
        "INSERT INTO usuarios (id, loja_id, email, senha_hash, papel) "
        "VALUES (:id, :loja, 'a@x.com', 'h', 'gerente')",
        id=usuario,
        loja=loja,
    )
    insert = "INSERT INTO leads_vistos (lead_id, usuario_id, visto_em) VALUES (:l, :u, now())"
    await _sql(db_url, insert, l=lead, u=usuario)
    with pytest.raises(IntegrityError):  # um visto por (lead, login)
        await _sql(db_url, insert, l=lead, u=usuario)
    with pytest.raises(IntegrityError):  # FK do lead
        await _sql(db_url, insert, l=uuid.uuid4(), u=usuario)

    await _sql(db_url, "DELETE FROM usuarios WHERE id = :u", u=usuario)
    assert await _sql(db_url, "SELECT 1 FROM leads_vistos") == []

    outro = uuid.uuid4()
    await _sql(
        db_url,
        "INSERT INTO usuarios (id, loja_id, email, senha_hash, papel) "
        "VALUES (:id, :loja, 'b@x.com', 'h', 'gerente')",
        id=outro,
        loja=loja,
    )
    await _sql(db_url, insert, l=lead, u=outro)
    await _sql(db_url, "DELETE FROM leads WHERE id = :l", l=lead)
    assert await _sql(db_url, "SELECT 1 FROM leads_vistos") == []
