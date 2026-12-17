"""Migration 0033 (spec 053): `perfil_loja.horario_observacao` e a conversao do texto antigo."""

import json
import uuid

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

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


async def _loja_com_horarios(url: str, horarios: dict[str, str]) -> uuid.UUID:
    loja = uuid.uuid4()
    await _sql(url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Loja')", id=loja)
    await _sql(
        url,
        "INSERT INTO perfil_loja (loja_id, nome_exibicao, horarios) "
        "VALUES (:id, 'Loja', CAST(:h AS jsonb))",
        id=loja,
        h=json.dumps(horarios),
    )
    return loja


async def _horarios(url: str, loja: uuid.UUID) -> tuple[dict[str, str], str]:
    linhas = await _sql(
        url,
        "SELECT horarios, horario_observacao FROM perfil_loja WHERE loja_id = :id",
        id=loja,
    )
    return dict(linhas[0]["horarios"]), str(linhas[0]["horario_observacao"])  # type: ignore[call-overload]


async def test_converte_o_texto_antigo_e_deixa_o_ilegivel_e_o_canonico(db_url: str) -> None:
    await aplicar_migrations(db_url, "0032")
    legivel = await _loja_com_horarios(
        db_url,
        {"Segunda a sexta": "9h às 19h", "Sábado": "9h às 17h", "Domingo e feriados": "Fechado"},
    )
    ilegivel = await _loja_com_horarios(db_url, {"Seg a sáb comercial": "9h às 18h"})
    canonico = await _loja_com_horarios(db_url, {"seg": "09:00-18:00", "sab": "09:00-13:00"})
    vazio = await _loja_com_horarios(db_url, {})

    await aplicar_migrations(db_url, "head")

    assert await _horarios(db_url, legivel) == (
        {
            "seg": "09:00-19:00",
            "ter": "09:00-19:00",
            "qua": "09:00-19:00",
            "qui": "09:00-19:00",
            "sex": "09:00-19:00",
            "sab": "09:00-17:00",
        },
        "Feriados: fechado",
    )
    assert await _horarios(db_url, ilegivel) == ({"Seg a sáb comercial": "9h às 18h"}, "")
    assert await _horarios(db_url, canonico) == (
        {"seg": "09:00-18:00", "sab": "09:00-13:00"},
        "",
    )
    assert await _horarios(db_url, vazio) == ({}, "")


async def test_sobe_e_desce_sem_perder_o_perfil(db_url: str) -> None:
    await aplicar_migrations(db_url, "0032")
    loja = await _loja_com_horarios(db_url, {"Segunda a sexta": "9h às 19h"})
    await aplicar_migrations(db_url, "head")
    await _descer_para(db_url, "0032")
    colunas = await _sql(
        db_url,
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name = 'perfil_loja' AND column_name = 'horario_observacao'",
    )
    assert colunas == []
    linhas = await _sql(db_url, "SELECT horarios FROM perfil_loja WHERE loja_id = :i", i=loja)
    assert len(linhas) == 1  # a conversao nao e desfeita, mas nada se perde
    await aplicar_migrations(db_url, "head")
