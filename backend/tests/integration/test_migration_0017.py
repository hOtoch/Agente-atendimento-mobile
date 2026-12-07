"""Migration 0017 (M26): admin geral sem loja; sobe sobre a 0016 com dados e desce sem erro."""

import uuid

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from tests.integration.conftest import alembic_config, aplicar_migrations

pytestmark = pytest.mark.integration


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


async def _colunas(url: str) -> dict[str, dict[str, object]]:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:

            def _ler(c):  # type: ignore[no-untyped-def]
                return {col["name"]: col for col in inspect(c).get_columns("usuarios")}

            return await conn.run_sync(_ler)
    finally:
        await engine.dispose()


async def _checks(url: str) -> set[str]:
    linhas = await _sql(
        url,
        "SELECT conname FROM pg_constraint WHERE conrelid = 'usuarios'::regclass AND contype='c'",
    )
    return {str(r["conname"]) for r in linhas}


INSERIR_ADMIN = (
    "INSERT INTO usuarios (id, loja_id, email, senha_hash, admin) "
    "VALUES (gen_random_uuid(), NULL, :email, 'h', true)"
)


async def test_sobe_e_desce_sem_erro(db_url: str) -> None:
    await aplicar_migrations(db_url, "0016")
    colunas = await _colunas(db_url)
    assert "admin" not in colunas and colunas["loja_id"]["nullable"] is False

    await aplicar_migrations(db_url, "head")
    colunas = await _colunas(db_url)
    assert "admin" in colunas and colunas["loja_id"]["nullable"] is True
    assert "equipe" in colunas  # a coluna antiga fica (rollback do CD)
    assert "ck_usuarios_admin_sem_loja" in await _checks(db_url)

    await _descer_para(db_url, "0016")
    colunas = await _colunas(db_url)
    assert "admin" not in colunas and colunas["loja_id"]["nullable"] is False
    assert "ck_usuarios_admin_sem_loja" not in await _checks(db_url)

    await aplicar_migrations(db_url, "head")


async def test_usuarios_de_loja_ficam_intactos(db_url: str) -> None:
    await aplicar_migrations(db_url, "0016")
    loja = uuid.uuid4()
    await _sql(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Loja')", id=loja)
    await _sql(
        db_url,
        "INSERT INTO usuarios (id, loja_id, email, senha_hash, equipe) "
        "VALUES (gen_random_uuid(), :loja, 'a@a.com', 'h', true)",
        loja=loja,
    )
    await aplicar_migrations(db_url, "head")
    (usuario,) = await _sql(db_url, "SELECT loja_id, admin, equipe, ativo FROM usuarios")
    assert usuario["loja_id"] == loja and usuario["admin"] is False
    assert usuario["equipe"] is True and usuario["ativo"] is True  # `equipe` nao muda


async def test_check_impede_admin_com_loja_e_usuario_comum_sem_loja(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    loja = uuid.uuid4()
    await _sql(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Loja')", id=loja)
    await _sql(db_url, INSERIR_ADMIN, email="adm@x.com")  # admin sem loja: ok
    with pytest.raises(IntegrityError):
        await _sql(
            db_url,
            "INSERT INTO usuarios (id, loja_id, email, senha_hash, admin) "
            "VALUES (gen_random_uuid(), :loja, 'b@x.com', 'h', true)",
            loja=loja,
        )
    with pytest.raises(IntegrityError):
        await _sql(
            db_url,
            "INSERT INTO usuarios (id, loja_id, email, senha_hash) "
            "VALUES (gen_random_uuid(), NULL, 'c@x.com', 'h')",
        )
    await _sql(
        db_url,
        "INSERT INTO usuarios (id, loja_id, email, senha_hash) "
        "VALUES (gen_random_uuid(), :loja, 'd@x.com', 'h')",
        loja=loja,
    )  # usuario de loja (admin falso por padrao): ok


async def test_downgrade_apaga_os_admins_e_mantem_os_de_loja(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    loja = uuid.uuid4()
    await _sql(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Loja')", id=loja)
    await _sql(db_url, INSERIR_ADMIN, email="adm@x.com")
    await _sql(
        db_url,
        "INSERT INTO usuarios (id, loja_id, email, senha_hash) "
        "VALUES (gen_random_uuid(), :loja, 'd@x.com', 'h')",
        loja=loja,
    )
    await _descer_para(db_url, "0016")
    assert [r["email"] for r in await _sql(db_url, "SELECT email FROM usuarios")] == ["d@x.com"]
