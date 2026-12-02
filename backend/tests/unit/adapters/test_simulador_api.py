"""Rota que abre a sessao do simulador (autenticada) e registra no Redis (aqui, em memoria)."""

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import httpx
import pytest

from app.application.auth.memoria import MemoriaSessoes
from app.application.canal import Canal
from app.application.onboarding import (
    GuardaLiberacao,
    SessoesSimuladorEmMemoria,
    SituacaoLojasEmMemoria,
)
from app.domain.onboarding import SituacaoAgente
from app.infra.dependencias import get_sessoes, get_sessoes_simulador
from app.main import app


@pytest.fixture
async def amb() -> AsyncIterator[
    tuple[httpx.AsyncClient, SessoesSimuladorEmMemoria, MemoriaSessoes]
]:
    simulador, sessoes = SessoesSimuladorEmMemoria(), MemoriaSessoes()
    app.dependency_overrides[get_sessoes_simulador] = lambda: simulador
    app.dependency_overrides[get_sessoes] = lambda: sessoes
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c, simulador, sessoes
    app.dependency_overrides.clear()


@pytest.mark.autenticacao_real
async def test_exige_sessao_da_loja(
    amb: tuple[httpx.AsyncClient, SessoesSimuladorEmMemoria, MemoriaSessoes],
) -> None:
    c, simulador, sessoes = amb
    loja = uuid4()
    assert (await c.post(f"/lojas/{loja}/simulador/sessoes")).status_code == 401
    c.cookies.set("sessao", await sessoes.criar(uuid4(), uuid4()))
    assert (await c.post(f"/lojas/{loja}/simulador/sessoes")).status_code == 403
    assert simulador.sessoes == set()


@pytest.mark.autenticacao_real
async def test_cria_sessao_registrada_que_faz_a_ia_atender(
    amb: tuple[httpx.AsyncClient, SessoesSimuladorEmMemoria, MemoriaSessoes],
) -> None:
    c, simulador, sessoes = amb
    loja = uuid4()
    c.cookies.set("sessao", await sessoes.criar(uuid4(), loja))
    r = await c.post(f"/lojas/{loja}/simulador/sessoes")
    assert r.status_code == 201
    sessao = r.json()["sessao"]
    assert len(sessao) <= 32 and UUID(sessao)  # cabe no SessaoPath do webchat
    assert (loja, sessao) in simulador.sessoes

    situacoes = SituacaoLojasEmMemoria()
    situacoes.adicionar(loja, "Loja", None, SituacaoAgente.AGUARDANDO_ONBOARDING)
    guarda = GuardaLiberacao(situacoes, simulador)
    assert await guarda.ia_atende(loja, Canal.WEBCHAT, sessao) is True
    assert await guarda.ia_atende(loja, Canal.WEBCHAT, uuid4().hex) is False
