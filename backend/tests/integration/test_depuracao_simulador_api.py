"""Rota de depuracao do Simulador (`.../sessoes/{sessao}/depuracao`, #161): app real + Postgres."""

from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.db.models import Conversa, Lead
from app.adapters.outbound.db.rastro import RastroSql
from app.application.agente.turno.rastro import montar_dados
from app.application.auth.memoria import MemoriaSessoes
from app.application.onboarding import SessoesSimuladorEmMemoria
from app.infra.dependencias import get_session, get_sessoes, get_sessoes_simulador
from app.main import app
from tests.integration.conftest import aplicar_migrations
from tests.integration.lojas import criar_loja_no_banco
from tests.unit.agente.turno.test_rastro import _resumo

pytestmark = pytest.mark.integration


class Ambiente:
    def __init__(
        self, client: httpx.AsyncClient, factory: async_sessionmaker[AsyncSession]
    ) -> None:
        self.client = client
        self.factory = factory
        self.simulador = SessoesSimuladorEmMemoria()
        self.sessoes = MemoriaSessoes()


@pytest.fixture
async def amb(db_url: str) -> AsyncIterator[Ambiente]:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        a = Ambiente(c, factory)
        app.dependency_overrides[get_session] = _sessao
        app.dependency_overrides[get_sessoes_simulador] = lambda: a.simulador
        app.dependency_overrides[get_sessoes] = lambda: a.sessoes
        yield a
    app.dependency_overrides.clear()
    await engine.dispose()


async def _registrar(amb: Ambiente, loja: str) -> str:
    sessao = uuid4().hex
    await amb.simulador.registrar(UUID(loja), sessao)
    return sessao


async def _lead_da_sessao(amb: Ambiente, loja: str, sessao: str) -> tuple[UUID, UUID]:
    async with amb.factory() as s:
        lead = Lead(loja_id=UUID(loja), telefone=sessao, canal="webchat")
        s.add(lead)
        await s.flush()
        conversa = Conversa(loja_id=UUID(loja), lead_id=lead.id, canal="webchat")
        s.add(conversa)
        await s.commit()
        return lead.id, conversa.id


async def _gravar_turnos(
    amb: Ambiente, loja: str, lead: UUID, conversa: UUID, n: int, *, com_preco: bool = True
) -> None:
    repo = RastroSql(amb.factory)
    for i in range(n):
        resumo = _resumo(
            entradas=("oi",),
            chamadas_llm=(
                {
                    "modelo": "claude-sonnet-5-5" if com_preco else "modelo-sem-preco",
                    "entrada": 100,
                    "saida": 20,
                    "cache_leitura": 0,
                    "cache_escrita": 0,
                    "latencia_ms": 300,
                },
            ),
            texto_final=f"t{i}",
        )
        await repo.gravar(
            loja_id=UUID(loja), lead_id=lead, conversa_id=conversa, dados=montar_dados(resumo)
        )


def _url(loja: str, sessao: str) -> str:
    return f"/lojas/{loja}/simulador/sessoes/{sessao}/depuracao"


async def test_lead_com_rastro(amb: Ambiente) -> None:
    loja = await criar_loja_no_banco("Loja Depuracao")
    sessao = await _registrar(amb, loja)
    lead, conversa = await _lead_da_sessao(amb, loja, sessao)
    await _gravar_turnos(amb, loja, lead, conversa, 3)

    r = await amb.client.get(_url(loja, sessao))

    assert r.status_code == 200
    corpo = r.json()
    assert corpo["lead_id"] == str(lead)
    assert corpo["detalhe"]["card"]["id"] == str(lead)
    assert isinstance(corpo["estado"], dict)
    assert [t["texto_final"] for t in corpo["turnos"]] == ["t2", "t1", "t0"]
    assert [t["rodada"] for t in corpo["turnos"]] == [3, 2, 1]
    resumo = corpo["resumo"]
    assert resumo["rodadas"] == 3
    assert resumo["tokens_entrada"] == 300
    assert resumo["tokens_saida"] == 60
    assert resumo["custo_parcial"] is False
    assert isinstance(resumo["custo_usd"], str)
    assert float(resumo["custo_usd"]) > 0


async def test_modelo_sem_preco_marca_custo_parcial(amb: Ambiente) -> None:
    loja = await criar_loja_no_banco("Loja Parcial")
    sessao = await _registrar(amb, loja)
    lead, conversa = await _lead_da_sessao(amb, loja, sessao)
    await _gravar_turnos(amb, loja, lead, conversa, 1, com_preco=False)

    resumo = (await amb.client.get(_url(loja, sessao))).json()["resumo"]

    assert resumo["custo_parcial"] is True
    assert resumo["rodadas"] == 1


async def test_sessao_sem_lead(amb: Ambiente) -> None:
    loja = await criar_loja_no_banco("Loja Sem Lead")
    sessao = await _registrar(amb, loja)

    r = await amb.client.get(_url(loja, sessao))

    assert r.status_code == 200
    assert r.json() == {
        "lead_id": None,
        "detalhe": None,
        "estado": None,
        "turnos": [],
        "resumo": {
            "rodadas": 0,
            "custo_usd": "0.000000",
            "custo_parcial": False,
            "tokens_entrada": 0,
            "tokens_saida": 0,
        },
    }


async def test_sessao_nao_registrada_404(amb: Ambiente) -> None:
    loja = await criar_loja_no_banco("Loja 404")

    r = await amb.client.get(_url(loja, uuid4().hex))

    assert r.status_code == 404
    assert r.json()["erros"][0]["caminho"] == "sessao"


async def test_sessao_de_outra_loja_404(amb: Ambiente) -> None:
    loja_a = await criar_loja_no_banco("Loja A")
    loja_b = await criar_loja_no_banco("Loja B")
    sessao = await _registrar(amb, loja_a)
    lead, conversa = await _lead_da_sessao(amb, loja_a, sessao)
    await _gravar_turnos(amb, loja_a, lead, conversa, 1)

    assert (await amb.client.get(_url(loja_b, sessao))).status_code == 404


@pytest.mark.autenticacao_real
async def test_sem_login_401(amb: Ambiente) -> None:
    loja = await criar_loja_no_banco("Loja Sem Login")
    sessao = await _registrar(amb, loja)

    assert (await amb.client.get(_url(loja, sessao))).status_code == 401


@pytest.mark.autenticacao_real
async def test_login_de_outra_loja_403(amb: Ambiente) -> None:
    loja = await criar_loja_no_banco("Loja Alheia")
    sessao = await _registrar(amb, loja)
    amb.client.cookies.set("sessao", await amb.sessoes.criar(uuid4(), uuid4()))

    assert (await amb.client.get(_url(loja, sessao))).status_code == 403
