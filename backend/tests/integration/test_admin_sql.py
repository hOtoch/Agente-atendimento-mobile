"""Admin geral no Postgres real: repositorio, comando, login sem loja e o 403 a cada requisicao."""

from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import UUID

import httpx
import pytest
from arq.connections import ArqRedis
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.auth.sessoes import SessoesRedis
from app.adapters.outbound.auth.usuarios import RepositorioUsuariosSql
from app.adapters.outbound.db.config import RepositorioLojasSql
from app.adapters.outbound.db.models import UsuarioRow
from app.infra.dependencias import get_session, get_sessoes
from app.main import app
from tests.integration.conftest import aplicar_migrations
from tests.unit.scripts.test_admin import carregar_admin

pytestmark = pytest.mark.integration

admin_script = carregar_admin()


async def _usuario(session: AsyncSession, nome: str, email: str) -> tuple[UUID, UUID]:
    loja = await RepositorioLojasSql(session).criar(nome)
    usuario = await RepositorioUsuariosSql(session).criar(loja, email, "h", senha_provisoria=False)
    await session.commit()
    return loja, usuario.id


async def test_repositorio_cria_e_lista_admins(session: AsyncSession) -> None:
    await _usuario(session, "Loja A", "dono@a.com")
    repo = RepositorioUsuariosSql(session)
    b = await repo.criar_admin("B@x.com", "h")
    await repo.criar_admin("a@x.com", "h")
    await session.commit()

    assert b.admin is True and b.loja_id is None and b.loja_nome is None
    assert b.situacao_agente is None and b.senha_provisoria is True and b.ativo is True
    assert [u.email for u in await repo.listar_admins()] == ["a@x.com", "b@x.com"]
    lido = await repo.obter_por_email("b@x.com")
    assert lido == b


async def test_usuario_de_loja_continua_com_loja_e_sem_admin(session: AsyncSession) -> None:
    loja, usuario = await _usuario(session, "Loja A", "dono@a.com")
    lido = await RepositorioUsuariosSql(session).obter_por_id(usuario)
    assert lido is not None
    assert lido.admin is False and lido.loja_id == loja and lido.loja_nome == "Loja A"
    assert lido.situacao_agente is not None


async def test_definir_ativo(session: AsyncSession) -> None:
    repo = RepositorioUsuariosSql(session)
    admin = await repo.criar_admin("a@x.com", "h")
    await repo.definir_ativo(admin.id, False)
    desativado = await repo.obter_por_id(admin.id)
    assert desativado is not None and desativado.ativo is False
    await repo.definir_ativo(admin.id, True)
    reativado = await repo.obter_por_id(admin.id)
    assert reativado is not None and reativado.ativo is True


async def test_banco_recusa_admin_com_loja_e_usuario_sem_loja(session: AsyncSession) -> None:
    loja, _ = await _usuario(session, "Loja A", "dono@a.com")
    session.add(UsuarioRow(loja_id=loja, email="x@x.com", senha_hash="h", admin=True))
    with pytest.raises(IntegrityError):
        await session.flush()
    await session.rollback()
    session.add(UsuarioRow(loja_id=None, email="y@y.com", senha_hash="h", admin=False))
    with pytest.raises(IntegrityError):
        await session.flush()
    await session.rollback()


async def test_script_cria_lista_desativa_e_reativa_no_banco(
    db_url: str, session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    await aplicar_migrations(db_url)
    assert await admin_script.executar(["--criar", "--email", "Adm@X.com"], db_url) == 0
    saida = capsys.readouterr().out
    assert "adm@x.com" in saida
    # e-mail existente: erro e nada gravado
    assert await admin_script.executar(["--criar", "--email", "adm@x.com"], db_url) == 2

    repo = RepositorioUsuariosSql(session)
    (admin,) = await repo.listar_admins()
    assert admin.loja_id is None and admin.admin is True
    # a senha impressa e a gravada (hash argon2 da senha provisoria)
    senha = next(t for t in saida.split() if len(t) >= 16 and t.isalnum())
    from app.adapters.outbound.auth.hasher import HasherSenhaArgon2

    assert await HasherSenhaArgon2().conferir(senha, admin.senha_hash)

    assert await admin_script.executar(["--listar"], db_url) == 0
    assert "adm@x.com" in capsys.readouterr().out
    assert await admin_script.executar(["--desativar", "--email", "adm@x.com"], db_url) == 0
    session.expire_all()
    assert (await repo.listar_admins())[0].ativo is False
    assert await admin_script.executar(["--reativar", "--email", "adm@x.com"], db_url) == 0
    session.expire_all()
    assert (await repo.listar_admins())[0].ativo is True
    assert await admin_script.executar(["--desativar", "--email", "x@x.com"], db_url) == 2


@pytest.fixture
async def client(
    db_url: str, redis_pool: ArqRedis, prefixo_redis: str
) -> AsyncIterator[httpx.AsyncClient]:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    sessoes = SessoesRedis(redis_pool, ttl_s=60, prefixo=prefixo_redis)

    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = _sessao
    app.dependency_overrides[get_sessoes] = lambda: sessoes
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c
    app.dependency_overrides.clear()
    async for chave in redis_pool.scan_iter(match=f"{prefixo_redis}*"):
        await redis_pool.delete(chave)
    await engine.dispose()


@pytest.mark.autenticacao_real
async def test_admin_entra_sem_loja_lista_lojas_e_perde_acesso_ao_desativar(
    client: httpx.AsyncClient, db_url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    engine = create_async_engine(db_url)
    async with async_sessionmaker(engine, expire_on_commit=False)() as s:
        await _usuario(s, "Zeta", "z@z.com")
        await _usuario(s, "Alfa", "a@a.com")
    await engine.dispose()
    assert await admin_script.executar(["--criar", "--email", "adm@x.com"], db_url) == 0
    senha = next(t for t in capsys.readouterr().out.split() if len(t) >= 16 and t.isalnum())

    r = await client.post("/auth/login", json={"email": "adm@x.com", "senha": senha})
    assert r.status_code == 200
    assert r.json()["loja_id"] is None and r.json()["admin"] is True
    assert (await client.get("/auth/eu")).json()["admin"] is True

    lojas = (await client.get("/admin/lojas")).json()
    assert [(x["nome"], x["email_dono"]) for x in lojas] == [
        ("Alfa", "a@a.com"),
        ("Zeta", "z@z.com"),
    ]
    assert all(x["perfil_em_analise"] is False for x in lojas)

    assert await admin_script.executar(["--desativar", "--email", "adm@x.com"], db_url) == 0
    # a sessao do teste usa outro prefixo no Redis: o que barra aqui e a conferencia no banco
    assert (await client.get("/admin/lojas")).status_code == 403


@pytest.mark.autenticacao_real
async def test_login_de_loja_com_equipe_antiga_no_banco_da_403(
    client: httpx.AsyncClient, db_url: str, redis_pool: ArqRedis, prefixo_redis: str
) -> None:
    engine = create_async_engine(db_url)
    async with async_sessionmaker(engine, expire_on_commit=False)() as s:
        loja, usuario = await _usuario(s, "Loja A", "eq@a.com")
        await s.execute(text("UPDATE usuarios SET equipe = true"))
        await s.commit()
    await engine.dispose()
    token = await SessoesRedis(redis_pool, ttl_s=60, prefixo=prefixo_redis).criar(usuario, loja)
    client.cookies.set("sessao", token)

    assert (await client.get("/admin/lojas")).status_code == 403
    assert (await client.get("/admin/qualidade/resumo")).status_code == 403
    assert "equipe" not in (await client.get("/auth/eu")).json()
