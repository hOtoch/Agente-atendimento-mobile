"""Ponta a ponta: conversa web de loja nao liberada grava e a IA fica calada, salvo no simulador.

A API recebe a mensagem, o processador do worker (`criar_processador`, com a trava real ligada
na composicao) roda o turno e nada sai no canal. A sessao registrada no Redis (simulador)
faz a mesma loja responder; uma sessao que so a API conhece (ex.: registro expirado) nao.
LLM falso; Postgres e Redis de teste.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import UUID

import httpx
import pytest
from arq.connections import ArqRedis
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.barramento.memoria import BarramentoEmMemoria
from app.adapters.outbound.db.models import Loja, Mensagem
from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.adapters.outbound.simulador.sessoes_redis import SessoesSimuladorRedis
from app.application.onboarding import SessoesSimuladorEmMemoria
from app.domain.onboarding import SituacaoAgente
from app.infra.composicao import criar_processador
from app.infra.dependencias import get_agendar, get_barramento, get_session, get_sessoes_simulador
from app.infra.seed import LOJA_DEMO_ID, semear
from app.main import app
from tests.integration.conftest import aplicar_migrations

pytestmark = pytest.mark.integration


class Ambiente:
    def __init__(
        self,
        client: httpx.AsyncClient,
        factory: async_sessionmaker[AsyncSession],
        barramento: BarramentoEmMemoria,
        redis: ArqRedis,
        prefixo: str,
    ) -> None:
        self.client = client
        self.factory = factory
        self.barramento = barramento
        self.redis = redis
        self.prefixo = prefixo
        self.agendadas: list[UUID] = []

    async def processar(self, conversa_id: UUID, llm: FakeLLM) -> None:
        processar = criar_processador(
            self.factory,
            redis=self.redis,  # type: ignore[arg-type]
            llm=llm,
            barramento=self.barramento,
            prefixo_simulador=self.prefixo,
        )
        await processar(conversa_id)

    async def contar(self, direcao: str) -> int:
        async with self.factory() as s:
            return (
                await s.execute(
                    select(func.count()).select_from(Mensagem).where(Mensagem.direcao == direcao)
                )
            ).scalar_one()


@pytest.fixture
async def amb(db_url: str, redis_pool: ArqRedis, prefixo_redis: str) -> AsyncIterator[Ambiente]:
    await aplicar_migrations(db_url)
    await semear(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:  # a loja demo nasce liberada: volta para o estado de loja nova
        await s.execute(
            update(Loja)
            .where(Loja.id == LOJA_DEMO_ID)
            .values(situacao_agente=SituacaoAgente.AGUARDANDO_LIBERACAO.value)
        )
        await s.commit()
    barramento = BarramentoEmMemoria()

    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            try:
                yield s
            except BaseException:
                await s.rollback()
                raise

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        a = Ambiente(c, factory, barramento, redis_pool, prefixo_redis)

        async def agendar(conversa_id: UUID) -> None:
            a.agendadas.append(conversa_id)

        app.dependency_overrides[get_session] = _sessao
        app.dependency_overrides[get_barramento] = lambda: barramento
        app.dependency_overrides[get_agendar] = lambda: agendar
        app.dependency_overrides[get_sessoes_simulador] = lambda: SessoesSimuladorRedis(
            redis_pool,  # type: ignore[arg-type]
            prefixo=prefixo_redis,
        )
        yield a
    app.dependency_overrides.clear()
    await engine.dispose()


async def _mensagem(a: Ambiente, sessao: str, texto: str = "oi, quero um iphone") -> UUID:
    r = await a.client.post(
        f"/lojas/{LOJA_DEMO_ID}/simulador/sessoes/{sessao}/mensagens",
        json={"id_cliente": "c1", "tipo": "texto", "texto": texto},
    )
    assert r.status_code == 202
    return UUID(r.json()["conversa_id"])


async def test_sessao_fora_do_redis_de_loja_nao_liberada_grava_e_nao_responde(
    amb: Ambiente,
) -> None:
    # a API aceita a sessao (registrada so na memoria dela); o worker consulta o Redis e nao a acha
    sessao = "sessao-expirada"
    memoria = SessoesSimuladorEmMemoria()
    await memoria.registrar(LOJA_DEMO_ID, sessao)
    app.dependency_overrides[get_sessoes_simulador] = lambda: memoria
    conversa = await _mensagem(amb, sessao)
    llm = FakeLLM([RespostaRoteirizada(texto="nao deveria sair")])

    await amb.processar(conversa, llm)

    assert await amb.contar("entrada") == 1  # a mensagem do cliente ficou gravada
    assert await amb.contar("saida") == 0
    assert llm.chamadas == []  # nem chegou ao LLM


async def test_simulador_da_loja_nao_liberada_responde(amb: Ambiente) -> None:
    r = await amb.client.post(f"/lojas/{LOJA_DEMO_ID}/simulador/sessoes")
    assert r.status_code == 201
    conversa = await _mensagem(amb, r.json()["sessao"])
    llm = FakeLLM([RespostaRoteirizada(texto="Oi! Em que posso ajudar?")])

    await amb.processar(conversa, llm)

    # spec 056: a 1a resposta sem nome e a abertura fixa do codigo, sem chamar o LLM
    assert llm.chamadas == []
    assert await amb.contar("saida") == 1
