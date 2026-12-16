"""Migration 0030 (spec 046): papel, vendedor e nome nos logins; login de loja vira gerente."""

import uuid

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.adapters.outbound.auth.usuarios import RepositorioUsuariosSql
from app.domain.acesso import Papel
from tests.integration.conftest import alembic_config, aplicar_migrations

pytestmark = pytest.mark.integration

COLUNAS = {"papel", "vendedor_id", "nome"}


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


async def _colunas(url: str) -> set[str]:
    linhas = await _sql(
        url, "SELECT column_name FROM information_schema.columns WHERE table_name = 'usuarios'"
    )
    return {str(r["column_name"]) for r in linhas}


async def _loja(url: str) -> uuid.UUID:
    loja = uuid.uuid4()
    await _sql(url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Loja')", id=loja)
    return loja


async def _vendedor(url: str, loja: uuid.UUID) -> uuid.UUID:
    vendedor = uuid.uuid4()
    await _sql(
        url,
        "INSERT INTO vendedores (id, loja_id, nome) VALUES (:id, :loja, 'Ana')",
        id=vendedor,
        loja=loja,
    )
    return vendedor


async def test_login_de_loja_vira_gerente_e_admin_fica_sem_papel(db_url: str) -> None:
    await aplicar_migrations(db_url, "0029")
    assert not COLUNAS & await _colunas(db_url)
    loja = await _loja(db_url)
    dono, admin = uuid.uuid4(), uuid.uuid4()
    await _sql(
        db_url,
        "INSERT INTO usuarios (id, loja_id, email, senha_hash, admin) "
        "VALUES (:id, :loja, 'dono@x.com', 'h', false)",
        id=dono,
        loja=loja,
    )
    await _sql(
        db_url,
        "INSERT INTO usuarios (id, loja_id, email, senha_hash, admin) "
        "VALUES (:id, NULL, 'adm@x.com', 'h', true)",
        id=admin,
    )

    await aplicar_migrations(db_url, "head")
    assert await _colunas(db_url) >= COLUNAS
    papeis = {r["id"]: r["papel"] for r in await _sql(db_url, "SELECT id, papel FROM usuarios")}
    assert papeis[dono] == "gerente"
    assert papeis[admin] is None

    await _descer_para(db_url, "0029")
    assert not COLUNAS & await _colunas(db_url)
    assert len(await _sql(db_url, "SELECT 1 FROM usuarios")) == 2


async def test_check_do_papel(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    loja = await _loja(db_url)
    insert = (
        "INSERT INTO usuarios (id, loja_id, email, senha_hash, admin, papel) "
        "VALUES (:id, :loja, :email, 'h', :admin, :papel)"
    )

    def _args(email: str, *, admin: bool, papel: str | None, com_loja: bool = True) -> dict:
        return {
            "id": uuid.uuid4(),
            "loja": loja if com_loja else None,
            "email": email,
            "admin": admin,
            "papel": papel,
        }

    await _sql(db_url, insert, **_args("g@x.com", admin=False, papel="gerente"))
    await _sql(db_url, insert, **_args("v@x.com", admin=False, papel="vendedor"))
    await _sql(db_url, insert, **_args("a@x.com", admin=True, papel=None, com_loja=False))
    with pytest.raises(IntegrityError):  # papel inventado
        await _sql(db_url, insert, **_args("x1@x.com", admin=False, papel="dono"))


async def test_login_de_loja_inserido_sem_papel_e_lido_como_gerente(db_url: str) -> None:
    """Rollback do CD: o codigo antigo cria login de loja (e admin) sem papel; nada quebra."""
    await aplicar_migrations(db_url, "head")
    loja = await _loja(db_url)
    await _sql(
        db_url,
        "INSERT INTO usuarios (id, loja_id, email, senha_hash) "
        "VALUES (gen_random_uuid(), :loja, 'antigo@x.com', 'h')",
        loja=loja,
    )
    await _sql(
        db_url,
        "INSERT INTO usuarios (id, loja_id, email, senha_hash, admin) "
        "VALUES (gen_random_uuid(), NULL, 'adm@x.com', 'h', true)",
    )
    engine = create_async_engine(db_url)
    try:
        async with AsyncSession(engine) as session:
            repo = RepositorioUsuariosSql(session)
            antigo = await repo.obter_por_email("antigo@x.com")
            admin = await repo.obter_por_email("adm@x.com")
    finally:
        await engine.dispose()
    assert antigo is not None and antigo.papel is Papel.GERENTE
    assert admin is not None and admin.papel is None


async def test_um_login_por_vendedor_e_set_null_ao_apagar_o_vendedor(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    loja = await _loja(db_url)
    vendedor = await _vendedor(db_url, loja)
    insert = (
        "INSERT INTO usuarios (id, loja_id, email, senha_hash, papel, vendedor_id) "
        "VALUES (:id, :loja, :email, 'h', 'vendedor', :v)"
    )
    primeiro = uuid.uuid4()
    await _sql(db_url, insert, id=primeiro, loja=loja, email="a@x.com", v=vendedor)
    with pytest.raises(IntegrityError):
        await _sql(db_url, insert, id=uuid.uuid4(), loja=loja, email="b@x.com", v=vendedor)
    # logins sem vendedor ligado nao disputam o indice
    for email in ("c@x.com", "d@x.com"):
        await _sql(db_url, insert, id=uuid.uuid4(), loja=loja, email=email, v=None)

    await _sql(db_url, "DELETE FROM vendedores WHERE id = :v", v=vendedor)
    linhas = await _sql(db_url, "SELECT vendedor_id FROM usuarios WHERE id = :id", id=primeiro)
    assert linhas[0]["vendedor_id"] is None
