"""Varredura: toda rota `/equipe/*` exige login (401) e usuario da equipe (403).

Percorre o OpenAPI do app; rotas novas da equipe entram na varredura sozinhas.
"""

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import httpx
import pytest

from app.application.auth.memoria import MemoriaSessoes, MemoriaUsuarios
from app.application.auth.modelos import LojaResumo
from app.infra.dependencias import get_leitor_lojas, get_repositorio_usuarios, get_sessoes
from app.main import app

pytestmark = pytest.mark.autenticacao_real

METODOS = ("get", "post", "put", "patch", "delete")
ID = "00000000-0000-0000-0000-000000000001"

Ambiente = tuple[httpx.AsyncClient, MemoriaUsuarios, MemoriaSessoes]


class LojasFalsas:
    def __init__(self, lojas: list[LojaResumo]) -> None:
        self._lojas = lojas

    async def listar(self) -> list[LojaResumo]:
        return self._lojas


def _rotas_da_equipe() -> list[tuple[str, str]]:
    caminhos: dict[str, dict[str, object]] = app.openapi()["paths"]
    return sorted(
        (metodo.upper(), caminho)
        for caminho, operacoes in caminhos.items()
        if caminho.startswith("/equipe")
        for metodo in operacoes
        if metodo in METODOS
    )


def _url(caminho: str) -> str:
    texto = caminho
    while "{" in texto:
        inicio, resto = texto.split("{", 1)
        texto = inicio + ID + resto.split("}", 1)[1]
    return texto


@pytest.fixture
async def ambiente() -> AsyncIterator[Ambiente]:
    usuarios, sessoes = MemoriaUsuarios(), MemoriaSessoes()
    app.dependency_overrides[get_sessoes] = lambda: sessoes
    app.dependency_overrides[get_repositorio_usuarios] = lambda: usuarios
    app.dependency_overrides[get_leitor_lojas] = lambda: LojasFalsas(
        [LojaResumo(UUID(ID), "Loja A"), LojaResumo(uuid4(), "Loja B")]
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c, usuarios, sessoes
    app.dependency_overrides.clear()


async def _logar(ambiente: Ambiente, *, equipe: bool) -> None:
    c, usuarios, sessoes = ambiente
    loja = uuid4()
    usuarios.adicionar_loja(loja, "Loja X")
    usuario = usuarios.adicionar(loja, "u@x.com", "h", equipe=equipe)
    c.cookies.set("sessao", await sessoes.criar(usuario.id, loja))


def test_a_lista_de_rotas_da_equipe_nao_esta_vazia() -> None:
    assert ("GET", "/equipe/lojas") in _rotas_da_equipe()


@pytest.mark.parametrize(("metodo", "caminho"), _rotas_da_equipe())
async def test_rota_da_equipe_sem_cookie_e_401(
    ambiente: Ambiente, metodo: str, caminho: str
) -> None:
    c, _, _ = ambiente
    r = await c.request(metodo, _url(caminho))
    assert r.status_code == 401, (metodo, caminho, r.text)


@pytest.mark.parametrize(("metodo", "caminho"), _rotas_da_equipe())
async def test_rota_da_equipe_com_usuario_comum_e_403(
    ambiente: Ambiente, metodo: str, caminho: str
) -> None:
    await _logar(ambiente, equipe=False)
    r = await ambiente[0].request(metodo, _url(caminho))
    assert r.status_code == 403, (metodo, caminho, r.text)


async def test_usuario_inativo_da_equipe_e_403(ambiente: Ambiente) -> None:
    await _logar(ambiente, equipe=True)
    _, usuarios, _ = ambiente
    for usuario_id in list(usuarios.por_id):
        usuarios.desativar(usuario_id)
    assert (await ambiente[0].get("/equipe/lojas")).status_code == 403


async def test_equipe_lista_todas_as_lojas(ambiente: Ambiente) -> None:
    await _logar(ambiente, equipe=True)
    r = await ambiente[0].get("/equipe/lojas")
    assert r.status_code == 200
    assert {(x["id"], x["nome"]) for x in r.json()} >= {(ID, "Loja A")}
    assert len(r.json()) == 2


async def test_desmarcar_vale_na_proxima_requisicao(ambiente: Ambiente) -> None:
    await _logar(ambiente, equipe=True)
    c, usuarios, _ = ambiente
    assert (await c.get("/equipe/lojas")).status_code == 200
    await usuarios.definir_equipe(next(iter(usuarios.por_id)), False)
    assert (await c.get("/equipe/lojas")).status_code == 403
