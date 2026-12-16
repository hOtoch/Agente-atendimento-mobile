"""Gestao de acessos da loja (spec 046) com o app real, o banco de teste e a autorizacao de verdade.

As sessoes ficam em memoria (compartilhadas com o app); o hash de senha e o do Argon2 real.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.auth.hasher import HasherSenhaArgon2
from app.adapters.outbound.auth.usuarios import RepositorioUsuariosSql
from app.adapters.outbound.db.config import RepositorioLojasSql
from app.adapters.outbound.db.models import UsuarioRow, Vendedor
from app.application.auth.memoria import LimiteTentativasMemoria, MemoriaSessoes
from app.domain.acesso import Papel
from app.infra.dependencias import get_limite_tentativas, get_session, get_sessoes
from app.main import app
from tests.integration.conftest import aplicar_migrations

pytestmark = [pytest.mark.integration, pytest.mark.autenticacao_real]


@dataclass
class Amb:
    client: httpx.AsyncClient
    factory: async_sessionmaker[AsyncSession]
    sessoes: MemoriaSessoes
    loja: UUID
    gerente_id: UUID

    def novo_cliente(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")


@pytest.fixture
async def amb(db_url: str) -> AsyncIterator[Amb]:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    hasher = HasherSenhaArgon2()
    async with factory() as s:
        loja = await RepositorioLojasSql(s).criar("Loja A")
        gerente = await RepositorioUsuariosSql(s).criar(
            loja, "dono@a.com", await hasher.gerar("senha-do-dono-1"), senha_provisoria=False
        )
        await s.commit()
    sessoes = MemoriaSessoes()
    limite = LimiteTentativasMemoria(janela_s=60)

    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = _sessao
    app.dependency_overrides[get_sessoes] = lambda: sessoes
    app.dependency_overrides[get_limite_tentativas] = lambda: limite
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        c.cookies.set("sessao", await sessoes.criar(gerente.id, loja, Papel.GERENTE, None))
        yield Amb(c, factory, sessoes, loja, gerente.id)
    app.dependency_overrides.clear()
    await engine.dispose()


async def _vendedor(a: Amb, nome: str = "Ana", *, loja: UUID | None = None) -> UUID:
    async with a.factory() as s:
        v = Vendedor(loja_id=loja or a.loja, nome=nome, peso_percentual=Decimal(0))
        s.add(v)
        await s.commit()
        return v.id


async def _outra_loja(a: Amb, email: str = "dono@b.com") -> tuple[UUID, UUID]:
    async with a.factory() as s:
        loja = await RepositorioLojasSql(s).criar("Loja B")
        usuario = await RepositorioUsuariosSql(s).criar(loja, email, "h", senha_provisoria=False)
        await s.commit()
    return loja, usuario.id


async def _usuario(a: Amb, email: str) -> UsuarioRow:
    async with a.factory() as s:
        return (await s.execute(select(UsuarioRow).where(UsuarioRow.email == email))).scalar_one()


async def _dar(a: Amb, **corpo: Any) -> httpx.Response:
    return await a.client.post(f"/lojas/{a.loja}/acessos", json=corpo)


async def test_dar_acesso_vendedor_devolve_senha_provisoria(amb: Amb) -> None:
    ana = await _vendedor(amb)
    r = await _dar(amb, email="  Ana@Loja.com", papel="vendedor", vendedor_id=str(ana))
    assert r.status_code == 201
    dados = r.json()
    senha = dados["senha_provisoria"]
    assert len(senha) >= 16
    assert dados["acesso"]["email"] == "ana@loja.com"
    assert dados["acesso"]["papel"] == "vendedor"
    assert dados["acesso"]["vendedor_nome"] == "Ana" and dados["acesso"]["ativo"] is True

    # o login entra com a senha provisoria, ja como vendedor, e deve trocar a senha
    async with amb.novo_cliente() as outro:
        login = await outro.post("/auth/login", json={"email": "ana@loja.com", "senha": senha})
        assert login.status_code == 200
        eu = (await outro.get("/auth/eu")).json()
        assert eu["papel"] == "vendedor" and eu["vendedor_id"] == str(ana)
        assert eu["senha_provisoria"] is True


async def test_a_senha_nao_volta_na_listagem(amb: Amb) -> None:
    ana = await _vendedor(amb)
    senha = (await _dar(amb, email="a@x.com", papel="vendedor", vendedor_id=str(ana))).json()[
        "senha_provisoria"
    ]
    r = await amb.client.get(f"/lojas/{amb.loja}/acessos")
    assert r.status_code == 200
    assert senha not in r.text and "senha" not in r.text
    por_email = {a["email"]: a for a in r.json()["acessos"]}
    assert set(por_email) == {"dono@a.com", "a@x.com"}
    assert por_email["dono@a.com"]["papel"] == "gerente"
    assert por_email["a@x.com"]["vendedor_nome"] == "Ana"


async def test_vendedor_sem_vendedor_id_422_e_de_outra_loja_422(amb: Amb) -> None:
    r = await _dar(amb, email="a@x.com", papel="vendedor")
    assert r.status_code == 422 and r.json()["erros"][0]["caminho"] == "vendedor_id"
    loja_b, _ = await _outra_loja(amb)
    estranho = await _vendedor(amb, "Estranho", loja=loja_b)
    r = await _dar(amb, email="a@x.com", papel="vendedor", vendedor_id=str(estranho))
    assert r.status_code == 422


async def test_email_de_outra_loja_409(amb: Amb) -> None:
    await _outra_loja(amb, "dono@b.com")
    r = await _dar(amb, email="DONO@b.com", papel="gerente")
    assert r.status_code == 409
    assert r.json()["erros"][0]["mensagem"] == "Este e-mail já tem acesso"


async def test_email_ja_ativo_409(amb: Amb) -> None:
    r = await _dar(amb, email="dono@a.com", papel="gerente")
    assert r.status_code == 409
    assert r.json()["erros"][0]["mensagem"] == "Este e-mail já tem acesso"


async def test_vendedor_que_ja_tem_login_409(amb: Amb) -> None:
    ana = await _vendedor(amb)
    assert (
        await _dar(amb, email="a@x.com", papel="vendedor", vendedor_id=str(ana))
    ).status_code == 201
    r = await _dar(amb, email="b@x.com", papel="vendedor", vendedor_id=str(ana))
    assert r.status_code == 409


async def test_gerente_com_nome_e_vendedor_opcionais(amb: Amb) -> None:
    r = await _dar(amb, email="g@x.com", papel="gerente", nome="Carlos")
    assert r.status_code == 201
    assert r.json()["acesso"]["nome"] == "Carlos" and r.json()["acesso"]["vendedor_id"] is None


async def test_tirar_acesso_derruba_sessoes(amb: Amb) -> None:
    ana = await _vendedor(amb)
    senha = (await _dar(amb, email="a@x.com", papel="vendedor", vendedor_id=str(ana))).json()[
        "senha_provisoria"
    ]
    async with amb.novo_cliente() as vendedor:
        await vendedor.post("/auth/login", json={"email": "a@x.com", "senha": senha})
        assert (await vendedor.get("/auth/eu")).status_code == 200
        uid = (await _usuario(amb, "a@x.com")).id

        r = await amb.client.delete(f"/lojas/{amb.loja}/acessos/{uid}")

        assert r.status_code == 204
        assert (
            await vendedor.get("/auth/eu")
        ).status_code == 401  # a proxima chamada leva ao login
        relogin = await vendedor.post("/auth/login", json={"email": "a@x.com", "senha": senha})
        assert relogin.status_code == 401  # login inativo nao entra
    assert (await _usuario(amb, "a@x.com")).ativo is False


async def test_reativar_pelo_email_de_login_inativo_da_mesma_loja(amb: Amb) -> None:
    ana = await _vendedor(amb)
    primeiro = (await _dar(amb, email="a@x.com", papel="vendedor", vendedor_id=str(ana))).json()
    uid = primeiro["acesso"]["usuario_id"]
    await amb.client.delete(f"/lojas/{amb.loja}/acessos/{uid}")

    r = await _dar(amb, email="a@x.com", papel="vendedor", vendedor_id=str(ana))

    assert r.status_code == 201
    assert r.json()["acesso"]["usuario_id"] == uid and r.json()["acesso"]["ativo"] is True
    assert r.json()["senha_provisoria"] != primeiro["senha_provisoria"]
    async with amb.novo_cliente() as outro:
        ok = await outro.post(
            "/auth/login", json={"email": "a@x.com", "senha": r.json()["senha_provisoria"]}
        )
        assert ok.status_code == 200


async def test_vendedor_com_login_inativo_ganha_outro_email(amb: Amb) -> None:
    ana = await _vendedor(amb)
    antigo = (await _dar(amb, email="a@x.com", papel="vendedor", vendedor_id=str(ana))).json()
    await amb.client.delete(f"/lojas/{amb.loja}/acessos/{antigo['acesso']['usuario_id']}")
    r = await _dar(amb, email="ana2@x.com", papel="vendedor", vendedor_id=str(ana))
    assert r.status_code == 201
    assert (await _usuario(amb, "a@x.com")).vendedor_id is None


async def test_redefinir_senha_devolve_nova_e_derruba_sessoes(amb: Amb) -> None:
    ana = await _vendedor(amb)
    primeira = (await _dar(amb, email="a@x.com", papel="vendedor", vendedor_id=str(ana))).json()
    async with amb.novo_cliente() as vendedor:
        await vendedor.post(
            "/auth/login", json={"email": "a@x.com", "senha": primeira["senha_provisoria"]}
        )
        uid = primeira["acesso"]["usuario_id"]

        r = await amb.client.post(f"/lojas/{amb.loja}/acessos/{uid}/senha")

        assert r.status_code == 200
        nova = r.json()["senha_provisoria"]
        assert nova != primeira["senha_provisoria"]
        assert (await vendedor.get("/auth/eu")).status_code == 401
        velha = await vendedor.post(
            "/auth/login", json={"email": "a@x.com", "senha": primeira["senha_provisoria"]}
        )
        assert velha.status_code == 401
        novo = await vendedor.post("/auth/login", json={"email": "a@x.com", "senha": nova})
        assert novo.status_code == 200
        assert (await vendedor.get("/auth/eu")).json()["senha_provisoria"] is True


async def test_ultimo_gerente_409(amb: Amb) -> None:
    r = await amb.client.delete(f"/lojas/{amb.loja}/acessos/{amb.gerente_id}")
    assert r.status_code == 409
    assert (await _usuario(amb, "dono@a.com")).ativo is True
    assert (await amb.client.get("/auth/eu")).status_code == 200

    # com outro gerente ativo, o primeiro pode sair
    await _dar(amb, email="g2@x.com", papel="gerente")
    assert (
        await amb.client.delete(f"/lojas/{amb.loja}/acessos/{amb.gerente_id}")
    ).status_code == 204


async def test_usuario_de_outra_loja_no_caminho_404(amb: Amb) -> None:
    _, estranho = await _outra_loja(amb)
    assert (await amb.client.delete(f"/lojas/{amb.loja}/acessos/{estranho}")).status_code == 404
    assert (await amb.client.post(f"/lojas/{amb.loja}/acessos/{estranho}/senha")).status_code == 404
    assert (await amb.client.delete(f"/lojas/{amb.loja}/acessos/{uuid4()}")).status_code == 404
    assert (await _usuario(amb, "dono@b.com")).ativo is True


async def test_vendedor_nao_entra_em_acessos(amb: Amb) -> None:
    ana = await _vendedor(amb)
    async with amb.novo_cliente() as v:
        v.cookies.set("sessao", await amb.sessoes.criar(uuid4(), amb.loja, Papel.VENDEDOR, ana))
        assert (await v.get(f"/lojas/{amb.loja}/acessos")).status_code == 403
        r = await v.post(
            f"/lojas/{amb.loja}/acessos", json={"email": "x@x.com", "papel": "gerente"}
        )
        assert r.status_code == 403


async def test_gerente_de_outra_loja_403(amb: Amb) -> None:
    loja_b, _ = await _outra_loja(amb)
    assert (await amb.client.get(f"/lojas/{loja_b}/acessos")).status_code == 403


async def test_admin_geral_tambem_gerencia_os_acessos(amb: Amb) -> None:
    async with amb.factory() as s:
        admin = await RepositorioUsuariosSql(s).criar_admin("adm@x.com", "h")
        await s.commit()
    async with amb.novo_cliente() as adm:
        adm.cookies.set("sessao", await amb.sessoes.criar(admin.id, None))
        assert (await adm.get(f"/lojas/{amb.loja}/acessos")).status_code == 200
        r = await adm.post(
            f"/lojas/{amb.loja}/acessos", json={"email": "g3@x.com", "papel": "gerente"}
        )
        assert r.status_code == 201


async def test_remover_vendedor_desativa_o_login_dele(amb: Amb) -> None:
    ana = await _vendedor(amb, "Ana")
    carlos = await _vendedor(amb, "Carlos")
    criado = (await _dar(amb, email="a@x.com", papel="vendedor", vendedor_id=str(ana))).json()
    gerente_ligado = (
        await _dar(amb, email="c@x.com", papel="gerente", vendedor_id=str(carlos))
    ).json()
    async with amb.novo_cliente() as vendedor, amb.novo_cliente() as gerente:
        await vendedor.post(
            "/auth/login", json={"email": "a@x.com", "senha": criado["senha_provisoria"]}
        )
        await gerente.post(
            "/auth/login", json={"email": "c@x.com", "senha": gerente_ligado["senha_provisoria"]}
        )

        # a lista salva so com a Nova: Ana e Carlos saem da lista (ficam inativos)
        r = await amb.client.put(
            f"/lojas/{amb.loja}/config/vendedores",
            json={"vendedores": [{"nome": "Nova", "peso_percentual": 100}]},
        )
        assert r.status_code == 200

        assert (await vendedor.get("/auth/eu")).status_code == 401
        assert (await _usuario(amb, "a@x.com")).ativo is False
        # login de gerente ligado ao vendedor nao e tocado
        assert (await gerente.get("/auth/eu")).status_code == 200
        assert (await _usuario(amb, "c@x.com")).ativo is True
