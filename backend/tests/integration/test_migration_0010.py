"""Migration 0010 (M13): sobe sobre a 0009 com dados, mantem padroes e desce sem erro."""

import uuid

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import create_async_engine

from tests.integration.conftest import alembic_config, aplicar_migrations

pytestmark = pytest.mark.integration

COLUNAS_PERFIL = {
    "garantia",
    "entrega_motoboy",
    "entrega_observacao",
    "nome_atendente",
    "papel_atendente",
    "comandos_cliente_ativos",
    "programa_indicacao",
}
COLUNAS_FOLLOWUP = {"textos_etapas", "recontato_antecedencia_dias"}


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


async def _consultar(url: str, sql: str, **params: object) -> list[dict[str, object]]:
    engine = create_async_engine(url)
    try:
        async with engine.begin() as conn:
            r = await conn.execute(text(sql), params)
            return [dict(m) for m in r.mappings()] if r.returns_rows else []
    finally:
        await engine.dispose()


async def _estrutura(url: str) -> tuple[set[str], dict[str, set[str]], dict[str, set[str]]]:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:

            def _ler(c):  # type: ignore[no-untyped-def]
                insp = inspect(c)
                tabelas = set(insp.get_table_names())
                colunas = {
                    t: {col["name"] for col in insp.get_columns(t)}
                    for t in ("perfil_loja", "config_followup")
                }
                indices = {
                    t: {i["name"] for i in insp.get_indexes(t)}
                    for t in ("rastro_turno", "fotos_estoque")
                    if t in tabelas
                }
                return tabelas, colunas, indices

            return await conn.run_sync(_ler)
    finally:
        await engine.dispose()


async def test_sobe_e_desce_sem_erro(db_url: str) -> None:
    await aplicar_migrations(db_url, "0009")
    tabelas, colunas, _ = await _estrutura(db_url)
    assert not {"rastro_turno", "fotos_estoque"} & tabelas
    assert not COLUNAS_PERFIL & colunas["perfil_loja"]

    await aplicar_migrations(db_url, "head")
    tabelas, colunas, indices = await _estrutura(db_url)
    assert {"rastro_turno", "fotos_estoque"} <= tabelas
    assert colunas["perfil_loja"] >= COLUNAS_PERFIL
    assert colunas["config_followup"] >= COLUNAS_FOLLOWUP
    assert {"ix_rastro_turno_lead_id_criado_em", "ix_rastro_turno_criado_em"} <= indices[
        "rastro_turno"
    ]
    assert {"ix_fotos_estoque_loja_id_modelo_cor", "ix_fotos_estoque_loja_id_sku"} <= indices[
        "fotos_estoque"
    ]

    await _descer_para(db_url, "0009")
    tabelas, colunas, _ = await _estrutura(db_url)
    assert not {"rastro_turno", "fotos_estoque"} & tabelas
    assert not COLUNAS_PERFIL & colunas["perfil_loja"]
    assert not COLUNAS_FOLLOWUP & colunas["config_followup"]

    await aplicar_migrations(db_url, "head")


async def test_lojas_existentes_ganham_padroes_e_mantem_intervalo_e_tentativas(
    db_url: str,
) -> None:
    await aplicar_migrations(db_url, "0009")
    loja = uuid.uuid4()
    await _consultar(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Loja')", id=loja)
    await _consultar(
        db_url,
        "INSERT INTO perfil_loja (loja_id, nome_exibicao) VALUES (:id, 'Loja')",
        id=loja,
    )
    await _consultar(db_url, "INSERT INTO config_followup (loja_id) VALUES (:id)", id=loja)

    await aplicar_migrations(db_url, "head")

    (perfil,) = await _consultar(db_url, "SELECT * FROM perfil_loja WHERE loja_id = :id", id=loja)
    assert perfil["garantia"] is None
    assert perfil["entrega_motoboy"] is False
    assert perfil["entrega_observacao"] is None
    assert perfil["nome_atendente"] is None
    assert perfil["papel_atendente"] is None
    assert perfil["comandos_cliente_ativos"] is True
    assert perfil["programa_indicacao"] is None

    (fu,) = await _consultar(db_url, "SELECT * FROM config_followup WHERE loja_id = :id", id=loja)
    assert fu["textos_etapas"] is None
    assert fu["recontato_antecedencia_dias"] == 2
    # lojas existentes mantem o que ja tinham (padroes antigos: 2 tentativas, 24 h)
    assert (fu["max_tentativas"], fu["intervalo_horas"]) == (2, 24)


async def test_lojas_novas_nascem_com_48h_e_3_tentativas(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    loja = uuid.uuid4()
    await _consultar(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Loja')", id=loja)
    await _consultar(db_url, "INSERT INTO config_followup (loja_id) VALUES (:id)", id=loja)
    (fu,) = await _consultar(db_url, "SELECT * FROM config_followup WHERE loja_id = :id", id=loja)
    assert (fu["max_tentativas"], fu["intervalo_horas"]) == (3, 48)


async def test_downgrade_restaura_os_padroes_antigos(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    await _descer_para(db_url, "0009")
    loja = uuid.uuid4()
    await _consultar(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Loja')", id=loja)
    await _consultar(db_url, "INSERT INTO config_followup (loja_id) VALUES (:id)", id=loja)
    (fu,) = await _consultar(db_url, "SELECT * FROM config_followup WHERE loja_id = :id", id=loja)
    assert (fu["max_tentativas"], fu["intervalo_horas"]) == (2, 24)


async def test_tabelas_novas_guardam_e_apagam_com_a_loja(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    loja, lead, conversa = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await _consultar(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Loja')", id=loja)
    await _consultar(
        db_url,
        "INSERT INTO leads (id, loja_id, telefone, canal) VALUES (:id, :loja, '5511', 'webchat')",
        id=lead,
        loja=loja,
    )
    await _consultar(
        db_url,
        "INSERT INTO conversas (id, loja_id, lead_id, canal) VALUES (:id, :loja, :lead, 'webchat')",
        id=conversa,
        loja=loja,
        lead=lead,
    )
    await _consultar(
        db_url,
        "INSERT INTO rastro_turno (id, loja_id, lead_id, conversa_id, rodada, dados) "
        "VALUES (gen_random_uuid(), :loja, :lead, :conversa, 1, '{}'::jsonb)",
        loja=loja,
        lead=lead,
        conversa=conversa,
    )
    await _consultar(
        db_url,
        "INSERT INTO fotos_estoque (id, loja_id, modelo, midia_url, ordem) "
        "VALUES (gen_random_uuid(), :loja, 'iPhone 15', 'https://x/y.jpg', 0)",
        loja=loja,
    )
    (rastro,) = await _consultar(db_url, "SELECT * FROM rastro_turno")
    assert rastro["criado_em"] is not None
    (foto,) = await _consultar(db_url, "SELECT * FROM fotos_estoque")
    assert foto["cor"] is None and foto["sku"] is None and foto["criado_em"] is not None

    await _consultar(db_url, "DELETE FROM lojas WHERE id = :id", id=loja)
    assert await _consultar(db_url, "SELECT 1 FROM rastro_turno") == []
    assert await _consultar(db_url, "SELECT 1 FROM fotos_estoque") == []
