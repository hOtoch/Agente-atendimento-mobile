"""Migration 0016 (M25): schema da qualidade; sobe sobre a 0015 com dados e desce sem erro."""

import uuid

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from tests.integration.conftest import alembic_config, aplicar_migrations

pytestmark = pytest.mark.integration

TABELAS = {"qualidade_dias", "qualidade_conversas", "qualidade_violacoes"}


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


async def _sql(url: str, sql: str, **params: object) -> list[dict[str, object]]:
    engine = create_async_engine(url)
    try:
        async with engine.begin() as conn:
            r = await conn.execute(text(sql), params)
            return [dict(m) for m in r.mappings()] if r.returns_rows else []
    finally:
        await engine.dispose()


async def _estrutura(url: str) -> tuple[set[str], set[str], dict[str, set[str]]]:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:

            def _ler(c):  # type: ignore[no-untyped-def]
                insp = inspect(c)
                tabelas = set(insp.get_table_names())
                colunas_usuarios = {col["name"] for col in insp.get_columns("usuarios")}
                indices = {
                    t: {i["name"] for i in insp.get_indexes(t)} for t in TABELAS if t in tabelas
                }
                return tabelas, colunas_usuarios, indices

            return await conn.run_sync(_ler)
    finally:
        await engine.dispose()


async def test_sobe_e_desce_sem_erro(db_url: str) -> None:
    await aplicar_migrations(db_url, "0015")
    tabelas, colunas, _ = await _estrutura(db_url)
    assert not TABELAS & tabelas and "equipe" not in colunas

    await aplicar_migrations(db_url, "head")
    tabelas, colunas, indices = await _estrutura(db_url)
    assert tabelas >= TABELAS and "equipe" in colunas
    assert "ix_qualidade_conversas_dia_loja_id" in indices["qualidade_conversas"]
    assert {"ix_qualidade_violacoes_resultado_id", "ix_qualidade_violacoes_metrica"} <= indices[
        "qualidade_violacoes"
    ]

    await _descer_para(db_url, "0015")
    tabelas, colunas, _ = await _estrutura(db_url)
    assert not TABELAS & tabelas and "equipe" not in colunas

    await aplicar_migrations(db_url, "head")


async def test_usuarios_existentes_nascem_sem_equipe(db_url: str) -> None:
    await aplicar_migrations(db_url, "0015")
    loja = uuid.uuid4()
    await _sql(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Loja')", id=loja)
    await _sql(
        db_url,
        "INSERT INTO usuarios (id, loja_id, email, senha_hash) "
        "VALUES (gen_random_uuid(), :loja, 'a@a.com', 'h')",
        loja=loja,
    )
    await aplicar_migrations(db_url, "head")
    (usuario,) = await _sql(db_url, "SELECT equipe FROM usuarios")
    assert usuario["equipe"] is False


async def test_tabelas_da_qualidade_guardam_e_apagam_em_cascata(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    loja, resultado, usuario = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    conversa, lead = uuid.uuid4(), uuid.uuid4()  # sem FK: o lead pode ser apagado no painel
    await _sql(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Loja')", id=loja)
    await _sql(
        db_url,
        "INSERT INTO usuarios (id, loja_id, email, senha_hash, equipe) "
        "VALUES (:id, :loja, 'eq@a.com', 'h', true)",
        id=usuario,
        loja=loja,
    )
    await _sql(db_url, "INSERT INTO qualidade_dias (dia, conversas) VALUES ('2026-12-06', 1)")
    inserir_conversa = (
        "INSERT INTO qualidade_conversas (id, dia, loja_id, lead_id, conversa_id, custo_sem_base) "
        "VALUES (:id, '2026-12-06', :loja, :lead, :conversa, false)"
    )
    await _sql(db_url, inserir_conversa, id=resultado, loja=loja, lead=lead, conversa=conversa)
    with pytest.raises(IntegrityError):  # UNIQUE(dia, conversa_id)
        await _sql(
            db_url, inserir_conversa, id=uuid.uuid4(), loja=loja, lead=lead, conversa=conversa
        )
    await _sql(
        db_url,
        "INSERT INTO qualidade_violacoes (id, resultado_id, metrica, checagem, turno_indice, "
        "motivo, trecho, nao_e_erro_por, nao_e_erro_em) VALUES (gen_random_uuid(), :r, 'regras', "
        "'ferramentas_demais', 2, 'm', '[{\"papel\": \"cliente\"}]'::jsonb, :u, now())",
        r=resultado,
        u=usuario,
    )
    (violacao,) = await _sql(db_url, "SELECT * FROM qualidade_violacoes")
    assert violacao["trecho"] == [{"papel": "cliente"}]

    # apagar o usuario que marcou "nao e erro" mantem a violacao (SET NULL)
    await _sql(db_url, "DELETE FROM usuarios WHERE id = :id", id=usuario)
    (violacao,) = await _sql(db_url, "SELECT * FROM qualidade_violacoes")
    assert violacao["nao_e_erro_por"] is None and violacao["nao_e_erro_em"] is not None

    # apagar a loja leva as conversas analisadas e, em cascata, as violacoes
    await _sql(db_url, "DELETE FROM lojas WHERE id = :id", id=loja)
    assert await _sql(db_url, "SELECT 1 FROM qualidade_conversas") == []
    assert await _sql(db_url, "SELECT 1 FROM qualidade_violacoes") == []
