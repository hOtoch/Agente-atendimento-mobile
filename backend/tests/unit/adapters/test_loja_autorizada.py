"""Dependencias `loja_autorizada`, `loja_autorizada_admin_altera` e `loja_autorizada_equipe`.

O dono so entra na propria loja; o admin (sessao sem loja, ativo no banco) le qualquer loja e
altera so onde a rota usa `loja_autorizada_admin_altera`. Desde a spec 046 o lojista tem papel:
`loja_autorizada` e `loja_autorizada_admin_altera` so deixam o gerente; `loja_autorizada_equipe`
deixa o gerente e o vendedor. Sessao sem papel (antiga) vale como gerente.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import APIRouter, Depends, FastAPI

from app.adapters.inbound.http.erros import registrar_handlers
from app.application.auth.admin import GerirAdmins
from app.application.auth.memoria import MemoriaSessoes, MemoriaUsuarios, SenhaSemHash
from app.application.auth.modelos import Usuario
from app.domain.acesso import Papel
from app.infra.dependencias import (
    get_sessoes,
    get_usuarios_da_autorizacao,
    loja_autorizada,
    loja_autorizada_admin_altera,
    loja_autorizada_equipe,
)

pytestmark = pytest.mark.autenticacao_real

ROTAS = [
    ("GET", "/so-loja/ping"),
    ("POST", "/so-loja/ping"),
    ("GET", "/admin-altera/ping"),
    ("POST", "/admin-altera/ping"),
    ("GET", "/equipe/ping"),
    ("POST", "/equipe/ping"),
]


@dataclass
class Ambiente:
    api: FastAPI
    cliente: httpx.AsyncClient
    sessoes: MemoriaSessoes
    usuarios: MemoriaUsuarios

    async def admin(self, *, ativo: bool = True) -> str:
        conta = await GerirAdmins(self.usuarios, SenhaSemHash(), self.sessoes).criar("adm@x.com")
        if not ativo:
            await GerirAdmins(self.usuarios, SenhaSemHash(), self.sessoes).desativar("adm@x.com")
        return await self.sessoes.criar(conta.usuario.id, None)


@pytest.fixture
async def ambiente() -> AsyncIterator[Ambiente]:
    sessoes, usuarios = MemoriaSessoes(), MemoriaUsuarios()
    api = FastAPI()
    registrar_handlers(api)
    so_loja = APIRouter(prefix="/so-loja", dependencies=[Depends(loja_autorizada)])
    admin_altera = APIRouter(
        prefix="/admin-altera", dependencies=[Depends(loja_autorizada_admin_altera)]
    )
    equipe = APIRouter(prefix="/equipe", dependencies=[Depends(loja_autorizada_equipe)])
    for router in (so_loja, admin_altera, equipe):

        @router.get("/ping")
        async def ping_get() -> dict[str, str]:
            return {"ok": "get"}

        @router.post("/ping")
        async def ping_post() -> dict[str, str]:
            return {"ok": "post"}

        api.include_router(router, prefix="/lojas/{loja_id}")
    api.dependency_overrides[get_sessoes] = lambda: sessoes
    api.dependency_overrides[get_usuarios_da_autorizacao] = lambda: usuarios
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api), base_url="http://t") as c:
        yield Ambiente(api, c, sessoes, usuarios)


def _caminho(loja: UUID, rota: str) -> str:
    return f"/lojas/{loja}{rota}"


@pytest.mark.parametrize(("metodo", "rota"), ROTAS)
async def test_sem_sessao_401(ambiente: Ambiente, metodo: str, rota: str) -> None:
    r = await ambiente.cliente.request(metodo, _caminho(uuid4(), rota))
    assert r.status_code == 401
    assert r.json()["erros"][0]["caminho"] == "sessao"


async def test_token_desconhecido_401(ambiente: Ambiente) -> None:
    r = await ambiente.cliente.get(
        _caminho(uuid4(), "/so-loja/ping"), cookies={"sessao": "inventado"}
    )
    assert r.status_code == 401


@pytest.mark.parametrize(("metodo", "rota"), ROTAS)
async def test_sessao_de_outra_loja_403(ambiente: Ambiente, metodo: str, rota: str) -> None:
    token = await ambiente.sessoes.criar(uuid4(), uuid4())
    r = await ambiente.cliente.request(metodo, _caminho(uuid4(), rota), cookies={"sessao": token})
    assert r.status_code == 403
    assert r.json()["erros"][0]["caminho"] == "loja_id"


@pytest.mark.parametrize(("metodo", "rota"), ROTAS)
async def test_sessao_da_loja_certa_passa_sem_consultar_o_banco(
    ambiente: Ambiente, metodo: str, rota: str
) -> None:
    class _BancoProibido(MemoriaUsuarios):
        async def obter_por_id(self, usuario_id: UUID) -> Usuario | None:
            raise AssertionError("o dono nao precisa consultar o banco")

    ambiente.api.dependency_overrides[get_usuarios_da_autorizacao] = _BancoProibido
    loja = uuid4()
    token = await ambiente.sessoes.criar(uuid4(), loja)
    r = await ambiente.cliente.request(metodo, _caminho(loja, rota), cookies={"sessao": token})
    assert r.status_code == 200


@pytest.mark.parametrize("rota", ["/so-loja/ping", "/admin-altera/ping"])
async def test_admin_ativo_le_qualquer_loja(ambiente: Ambiente, rota: str) -> None:
    token = await ambiente.admin()
    r = await ambiente.cliente.get(_caminho(uuid4(), rota), cookies={"sessao": token})
    assert r.status_code == 200


async def test_admin_ativo_altera_onde_e_liberado(ambiente: Ambiente) -> None:
    token = await ambiente.admin()
    r = await ambiente.cliente.post(
        _caminho(uuid4(), "/admin-altera/ping"), cookies={"sessao": token}
    )
    assert r.status_code == 200


async def test_admin_ativo_nao_altera_onde_so_a_loja_mexe(ambiente: Ambiente) -> None:
    token = await ambiente.admin()
    r = await ambiente.cliente.post(_caminho(uuid4(), "/so-loja/ping"), cookies={"sessao": token})
    assert r.status_code == 403
    assert r.json()["erros"][0]["caminho"] == "loja_id"


@pytest.mark.parametrize(("metodo", "rota"), ROTAS)
async def test_admin_desativado_403(ambiente: Ambiente, metodo: str, rota: str) -> None:
    token = await ambiente.admin(ativo=False)
    r = await ambiente.cliente.request(metodo, _caminho(uuid4(), rota), cookies={"sessao": token})
    assert r.status_code == 403


@pytest.mark.parametrize(("metodo", "rota"), ROTAS)
async def test_sessao_sem_loja_de_usuario_inexistente_403(
    ambiente: Ambiente, metodo: str, rota: str
) -> None:
    token = await ambiente.sessoes.criar(uuid4(), None)
    r = await ambiente.cliente.request(metodo, _caminho(uuid4(), rota), cookies={"sessao": token})
    assert r.status_code == 403


@pytest.mark.parametrize(("metodo", "rota"), ROTAS)
async def test_gerente_passa_em_toda_rota_da_propria_loja(
    ambiente: Ambiente, metodo: str, rota: str
) -> None:
    loja = uuid4()
    token = await ambiente.sessoes.criar(uuid4(), loja, Papel.GERENTE, None)
    r = await ambiente.cliente.request(metodo, _caminho(loja, rota), cookies={"sessao": token})
    assert r.status_code == 200


@pytest.mark.parametrize(("metodo", "rota"), ROTAS)
async def test_sessao_sem_papel_vale_como_gerente(
    ambiente: Ambiente, metodo: str, rota: str
) -> None:
    loja = uuid4()
    token = await ambiente.sessoes.criar(uuid4(), loja)
    r = await ambiente.cliente.request(metodo, _caminho(loja, rota), cookies={"sessao": token})
    assert r.status_code == 200


@pytest.mark.parametrize("metodo", ["GET", "POST"])
async def test_vendedor_passa_so_na_rota_de_equipe(ambiente: Ambiente, metodo: str) -> None:
    loja = uuid4()
    token = await ambiente.sessoes.criar(uuid4(), loja, Papel.VENDEDOR, uuid4())
    cookies = {"sessao": token}
    ok = await ambiente.cliente.request(metodo, _caminho(loja, "/equipe/ping"), cookies=cookies)
    assert ok.status_code == 200
    for rota in ("/so-loja/ping", "/admin-altera/ping"):
        r = await ambiente.cliente.request(metodo, _caminho(loja, rota), cookies=cookies)
        assert r.status_code == 403, rota
        assert r.json()["erros"][0]["caminho"] == "loja_id"


@pytest.mark.parametrize(("metodo", "rota"), ROTAS)
async def test_vendedor_de_outra_loja_403(ambiente: Ambiente, metodo: str, rota: str) -> None:
    token = await ambiente.sessoes.criar(uuid4(), uuid4(), Papel.VENDEDOR, uuid4())
    r = await ambiente.cliente.request(metodo, _caminho(uuid4(), rota), cookies={"sessao": token})
    assert r.status_code == 403


async def test_admin_ativo_le_a_rota_de_equipe_e_nao_escreve(ambiente: Ambiente) -> None:
    token = await ambiente.admin()
    cookies = {"sessao": token}
    assert (
        await ambiente.cliente.get(_caminho(uuid4(), "/equipe/ping"), cookies=cookies)
    ).status_code == 200
    assert (
        await ambiente.cliente.post(_caminho(uuid4(), "/equipe/ping"), cookies=cookies)
    ).status_code == 403
