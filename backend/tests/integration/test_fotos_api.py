"""Fotos do estoque: repositorio Postgres e rotas (app real + Postgres isolado)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.db.fotos import RepositorioFotosSql, RepositorioFotosSqlIsolado
from app.adapters.outbound.midia.disco import ArmazenamentoMidiaDisco
from app.infra.dependencias import get_armazenamento_midia, get_session
from app.infra.ganchos import fotos as ganchos_fotos
from app.infra.settings import Settings
from app.main import app
from tests.integration.conftest import aplicar_migrations
from tests.integration.lojas import criar_loja_no_banco

pytestmark = pytest.mark.integration

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 32


@pytest.fixture
async def amb(
    db_url: str, tmp_path: Path
) -> AsyncIterator[tuple[httpx.AsyncClient, async_sessionmaker[AsyncSession]]]:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    armazenamento = ArmazenamentoMidiaDisco(tmp_path)
    app.dependency_overrides[get_armazenamento_midia] = lambda: armazenamento
    app.dependency_overrides[get_session] = _sessao
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c, factory
    app.dependency_overrides.clear()
    await engine.dispose()


async def _enviar(
    c: httpx.AsyncClient,
    loja: str | UUID,
    *,
    modelo: str = "iPhone 16",
    cor: str | None = "Preto",
    sku: str | None = None,
    conteudo: bytes = JPEG,
    tipo: str = "image/jpeg",
) -> httpx.Response:
    dados = {"modelo": modelo}
    if cor is not None:
        dados["cor"] = cor
    if sku is not None:
        dados["sku"] = sku
    return await c.post(
        f"/lojas/{loja}/estoque/fotos", data=dados, files={"arquivo": ("f", conteudo, tipo)}
    )


async def test_upload_listagem_e_remocao(amb) -> None:  # type: ignore[no-untyped-def]
    c, _ = amb
    loja = await criar_loja_no_banco("Loja Fotos")

    r = await _enviar(c, loja)
    assert r.status_code == 201, r.text
    foto = r.json()
    assert foto["modelo"] == "iPhone 16"
    assert foto["cor"] == "Black"
    assert foto["sku"] is None
    assert foto["ordem"] == 0
    assert foto["midia_url"].startswith("http://localhost:8000/midias/")

    lista = await c.get(f"/lojas/{loja}/estoque/fotos")
    assert lista.status_code == 200
    assert [f["id"] for f in lista.json()["fotos"]] == [foto["id"]]

    nome = foto["midia_url"].rsplit("/", 1)[-1]
    servida = await c.get(f"/midias/{nome}")
    assert servida.status_code == 200
    assert servida.content == JPEG

    apagada = await c.delete(f"/lojas/{loja}/estoque/fotos/{foto['id']}")
    assert apagada.status_code == 204
    assert (await c.get(f"/lojas/{loja}/estoque/fotos")).json() == {"fotos": []}
    assert (await c.delete(f"/lojas/{loja}/estoque/fotos/{foto['id']}")).status_code == 404


async def test_quarta_foto_do_mesmo_item_e_422(amb) -> None:  # type: ignore[no-untyped-def]
    c, _ = amb
    loja = await criar_loja_no_banco("Loja Limite")
    for n in range(3):
        r = await _enviar(c, loja)
        assert r.status_code == 201
        assert r.json()["ordem"] == n
    r = await _enviar(c, loja)
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == "arquivo"
    assert (await _enviar(c, loja, cor="Azul")).status_code == 201


async def test_validacoes_de_tipo_e_de_campo(amb) -> None:  # type: ignore[no-untyped-def]
    c, _ = amb
    loja = await criar_loja_no_banco("Loja Validacao")
    html = await _enviar(c, loja, conteudo=b"<html>", tipo="text/html")
    assert html.status_code == 415
    disfarcado = await _enviar(c, loja, conteudo=b"<script>x</script>", tipo="image/jpeg")
    assert disfarcado.status_code == 415
    sem_modelo = await _enviar(c, loja, modelo="  ")
    assert sem_modelo.status_code == 422
    assert sem_modelo.json()["erros"][0]["caminho"] == "modelo"
    sem_campo = await c.post(
        f"/lojas/{loja}/estoque/fotos", files={"arquivo": ("f", JPEG, "image/jpeg")}
    )
    assert sem_campo.status_code == 422


async def test_loja_nao_ve_nem_apaga_foto_de_outra(amb) -> None:  # type: ignore[no-untyped-def]
    c, _ = amb
    a = await criar_loja_no_banco("Loja A")
    b = await criar_loja_no_banco("Loja B")
    foto = (await _enviar(c, a)).json()
    assert (await c.get(f"/lojas/{b}/estoque/fotos")).json() == {"fotos": []}
    assert (await c.delete(f"/lojas/{b}/estoque/fotos/{foto['id']}")).status_code == 404
    assert len((await c.get(f"/lojas/{a}/estoque/fotos")).json()["fotos"]) == 1


async def test_repositorio_sql_ordena_e_isola(amb) -> None:  # type: ignore[no-untyped-def]
    _, factory = amb
    loja = UUID(str(await criar_loja_no_banco("Loja Repo")))
    outra = UUID(str(await criar_loja_no_banco("Outra")))
    async with factory() as s:
        repo = RepositorioFotosSql(s)
        a = await repo.adicionar(
            loja, modelo="iPhone 16", cor="Black", sku=None, midia_url="u1", ordem=1
        )
        b = await repo.adicionar(
            loja, modelo="iPhone 16", cor="Black", sku=None, midia_url="u0", ordem=0
        )
        await repo.adicionar(outra, modelo="iPhone 16", cor=None, sku=None, midia_url="x", ordem=0)
        await s.commit()
        fotos = await repo.listar(loja)
        assert [f.id for f in fotos] == [b.id, a.id]
        assert await repo.remover(outra, a.id) is False
        assert await repo.remover(loja, a.id) is True
        await s.commit()
    assert [f.midia_url for f in await RepositorioFotosSqlIsolado(factory).listar(loja)] == ["u0"]


async def test_gancho_devolve_repositorio_que_le_o_banco(amb) -> None:  # type: ignore[no-untyped-def]
    c, factory = amb
    loja = await criar_loja_no_banco("Loja Gancho")
    foto = (await _enviar(c, loja)).json()
    repo = ganchos_fotos.criar(factory, Settings())
    assert repo is not None
    assert [str(f.id) for f in await repo.listar(UUID(str(loja)))] == [foto["id"]]
    assert await repo.listar(uuid4()) == []
