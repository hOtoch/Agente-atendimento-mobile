"""`/equipe/qualidade` com o app real e um banco de teste isolado (criterios de aceite da T4)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import date
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.auth.usuarios import RepositorioUsuariosSql
from app.adapters.outbound.db.config import RepositorioLojasSql
from app.adapters.outbound.db.models import QualidadeConversaRow, QualidadeViolacaoRow
from app.application.auth.modelos import SessaoAtual
from app.infra.dependencias import equipe_autorizada, get_session
from app.main import app
from tests.integration.conftest import aplicar_migrations

pytestmark = pytest.mark.integration

DIA = date(2026, 12, 6)
Ambiente = tuple[httpx.AsyncClient, async_sessionmaker[AsyncSession], UUID]


@pytest.fixture
async def ambiente(db_url: str) -> AsyncIterator[Ambiente]:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        loja = await RepositorioLojasSql(s).criar("Loja A")
        usuario = await RepositorioUsuariosSql(s).criar(
            loja, "equipe@x.com", "h", senha_provisoria=False
        )
        await s.commit()

    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = _sessao
    app.dependency_overrides[equipe_autorizada] = lambda: SessaoAtual(usuario.id, loja, "t")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c, factory, loja
    app.dependency_overrides.clear()
    await engine.dispose()


async def _popular(factory: async_sessionmaker[AsyncSession], loja: UUID, n: int) -> list[UUID]:
    """`n` conversas no dia; devolve os ids das violacoes de Fala fiel (1 nas 4 primeiras)."""
    violacoes: list[UUID] = []
    async with factory() as s:
        for i in range(n):
            conversa = QualidadeConversaRow(dia=DIA, loja_id=loja, conversa_id=uuid4())
            s.add(conversa)
            await s.flush()
            if i < 4:
                v = QualidadeViolacaoRow(
                    resultado_id=conversa.id,
                    metrica="fala_fiel",
                    checagem="acao_fantasma",
                    turno_indice=1,
                    motivo="m",
                    trecho={"cliente": ["oi"], "respostas": ["Já avisei o vendedor."]},
                )
                s.add(v)
                await s.flush()
                violacoes.append(v.id)
        await s.commit()
    return violacoes


def _fala_fiel(resumo: dict) -> dict:  # type: ignore[type-arg]
    return next(m for m in resumo["metricas"] if m["metrica"] == "fala_fiel")


async def test_resumo_fala_fiel_90_por_cento_de_40_conversas(ambiente: Ambiente) -> None:
    c, factory, loja = ambiente
    await _popular(factory, loja, 40)
    r = await c.get("/equipe/qualidade/resumo", params={"de": "2026-12-01", "ate": "2026-12-07"})
    assert r.status_code == 200
    assert r.json()["analisadas"] == 40
    assert _fala_fiel(r.json()) == {
        "metrica": "fala_fiel",
        "percentual": 90.0,
        "aprovadas": 36,
        "analisadas": 40,
        "variacao": None,
    }


async def test_nao_e_erro_sai_da_conta_e_desfazer_volta(ambiente: Ambiente) -> None:
    c, factory, loja = ambiente
    vids = await _popular(factory, loja, 10)
    params = {"de": "2026-12-01", "ate": "2026-12-07"}
    url = f"/equipe/qualidade/violacoes/{vids[0]}/nao-e-erro"

    assert (await c.put(url)).status_code == 204
    resumo = (await c.get("/equipe/qualidade/resumo", params=params)).json()
    assert _fala_fiel(resumo)["aprovadas"] == 7  # 10 - 4 violacoes + 1 marcada
    detalhe = (await c.get(f"/equipe/qualidade/violacoes/{vids[0]}")).json()
    assert detalhe["nao_e_erro"]["por_email"] == "equipe@x.com"
    assert detalhe["trecho"]["respostas"] == ["Já avisei o vendedor."]

    assert (await c.delete(url)).status_code == 204
    resumo = (await c.get("/equipe/qualidade/resumo", params=params)).json()
    assert _fala_fiel(resumo)["aprovadas"] == 6


async def test_serie_com_dia_sem_analise_e_lista_de_violacoes(ambiente: Ambiente) -> None:
    c, factory, loja = ambiente
    await _popular(factory, loja, 10)
    params = {"de": "2026-12-05", "ate": "2026-12-07"}
    serie = (await c.get("/equipe/qualidade/serie", params=params)).json()
    assert [p["sem_analise"] for p in serie] == [True, False, True]
    assert serie[0]["metricas"]["regras"] is None
    assert serie[1]["metricas"]["fala_fiel"] == 60.0

    lista = (await c.get("/equipe/qualidade/violacoes", params=params)).json()
    assert lista["total"] == 4 and lista["itens"][0]["loja_nome"] == "Loja A"


async def test_violacao_inexistente_e_404(ambiente: Ambiente) -> None:
    c, _, _ = ambiente
    url = f"/equipe/qualidade/violacoes/{uuid4()}"
    assert (await c.get(url)).status_code == 404
    assert (await c.put(url + "/nao-e-erro")).status_code == 404
    assert (await c.delete(url + "/nao-e-erro")).status_code == 404
