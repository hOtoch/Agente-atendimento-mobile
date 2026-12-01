"""Vigia do silencio com Redis/arq e Postgres reais (canal falso, sem LLM, nada pago)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from arq.connections import ArqRedis
from arq.worker import Worker, func
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.db.atendimento import RepositorioAtendimentoSql
from app.adapters.outbound.db.conversas import RepositorioConversasSql
from app.adapters.outbound.db.models import Evento, Lead, Mensagem
from app.adapters.outbound.db.processamento import RegistroEventosSql, RepositorioProcessamentoSql
from app.application.canal import Canal, MensagemEntrada, TipoMensagem
from app.application.entrada.vigia import AgendarVigia, id_do_job
from app.application.vigia import AVISO_VENDEDOR, MENSAGEM_VIGIA, Vigia
from app.infra.fila import TravaRedis
from app.infra.ganchos.vigia import AgendadorVigiaArq, LeituraVigiaSql, LocalizadorEntradaSql
from app.infra.seed import LOJA_DEMO_ID, semear
from tests.unit.application.agente.apoio_processar import CanalEmMemoria

pytestmark = pytest.mark.integration


@pytest.fixture
async def factory(db_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(db_url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


def _msg(id_externo: str) -> MensagemEntrada:
    return MensagemEntrada(
        LOJA_DEMO_ID, Canal.WEBCHAT, id_externo, "s1", TipoMensagem.TEXTO, "oi", None,
        datetime.now(UTC),
    )  # fmt: skip


async def _registrar(session: AsyncSession, id_externo: str) -> tuple[UUID, UUID, MensagemEntrada]:
    repo = RepositorioConversasSql(session)
    lead_id, conversa_id = await repo.obter_ou_criar(LOJA_DEMO_ID, Canal.WEBCHAT, "s1")
    msg = _msg(id_externo)
    assert await repo.registrar_entrada(conversa_id, msg)
    return lead_id, conversa_id, msg


def _vigia(
    session: AsyncSession, canal: CanalEmMemoria, redis_pool: ArqRedis, prefixo: str
) -> Vigia:
    return Vigia(
        conversas=RepositorioProcessamentoSql(session),
        leitura=LeituraVigiaSql(session),
        atendimento=RepositorioAtendimentoSql(session),
        eventos=RegistroEventosSql(session),
        canais={Canal.WEBCHAT: canal},
        trava=TravaRedis(redis_pool, prefixo=prefixo),
    )


async def _eventos(session: AsyncSession, tipo: str) -> list[Evento]:
    linhas = await session.execute(select(Evento).where(Evento.tipo == tipo))
    return list(linhas.scalars())


async def test_gancho_agenda_um_job_por_mensagem_no_arq(
    db_url: str,
    session: AsyncSession,
    factory: async_sessionmaker[AsyncSession],
    redis_pool: ArqRedis,
    prefixo_redis: str,
) -> None:
    await semear(db_url)
    _, conversa_id, msg = await _registrar(session, "ext-vigia-1")
    fila = f"{prefixo_redis}fila"
    gancho = AgendarVigia(
        localizar=LocalizadorEntradaSql(factory),
        agendador=AgendadorVigiaArq(lambda: redis_pool, prefixo=prefixo_redis, nome_fila=fila),
        vigia_segundos=60.0,
    )

    await gancho(conversa_id, msg)
    await gancho(conversa_id, msg)  # reentrega: o job id e o mesmo

    jobs = await redis_pool.queued_jobs(queue_name=fila)
    assert len(jobs) == 1
    job = jobs[0]
    mensagem_id = (
        await session.execute(select(Mensagem.id).where(Mensagem.id_externo == "ext-vigia-1"))
    ).scalar_one()
    assert job.function == "vigia"
    assert job.args == (str(conversa_id), str(mensagem_id))
    assert job.job_id == f"{prefixo_redis}{id_do_job(mensagem_id)}"
    assert job.enqueue_time is not None
    # adiado ~60 s: o score da fila e o instante de execucao
    (_, score), *_ = await redis_pool.zrange(fila, 0, -1, withscores=True)
    assert score / 1000 - job.enqueue_time.timestamp() == pytest.approx(60.0, abs=2.0)


async def test_mensagem_sem_resposta_recebe_o_aviso_e_o_evento_no_banco(
    db_url: str, session: AsyncSession, redis_pool: ArqRedis, prefixo_redis: str
) -> None:
    await semear(db_url)
    lead_id, conversa_id, msg = await _registrar(session, "ext-vigia-2")
    mensagem_id = (
        await session.execute(select(Mensagem.id).where(Mensagem.id_externo == "ext-vigia-2"))
    ).scalar_one()
    canal = CanalEmMemoria()
    vigia = _vigia(session, canal, redis_pool, prefixo_redis)

    assert await vigia(conversa_id, mensagem_id) is True
    assert canal.textos == [MENSAGEM_VIGIA]
    (evento,) = await _eventos(session, "vigia_disparou")
    assert evento.payload == {"mensagem_id": str(mensagem_id), "dono": "ia"}
    assert evento.lead_id == lead_id
    saidas = (
        (await session.execute(select(Mensagem).where(Mensagem.direcao == "saida"))).scalars().all()
    )
    assert [m.conteudo for m in saidas] == [MENSAGEM_VIGIA]

    assert await vigia(conversa_id, mensagem_id) is True  # a propria saida cobre a entrada
    assert canal.textos == [MENSAGEM_VIGIA]


async def test_saida_do_vendedor_depois_da_entrada_evita_o_aviso(
    db_url: str, session: AsyncSession, redis_pool: ArqRedis, prefixo_redis: str
) -> None:
    await semear(db_url)
    _, conversa_id, _ = await _registrar(session, "ext-vigia-3")
    mensagem_id = (
        await session.execute(select(Mensagem.id).where(Mensagem.id_externo == "ext-vigia-3"))
    ).scalar_one()
    await RepositorioConversasSql(session).registrar_saida_vendedor(
        conversa_id,
        loja_id=LOJA_DEMO_ID,
        canal=Canal.WEBCHAT,
        id_externo=f"v-{uuid4().hex}",
        tipo=TipoMensagem.TEXTO,
        texto="Ja vou te atender!",
        midia_url=None,
    )
    canal = CanalEmMemoria()

    await _vigia(session, canal, redis_pool, prefixo_redis)(conversa_id, mensagem_id)

    assert canal.enviadas == []
    assert await _eventos(session, "vigia_disparou") == []


async def test_dono_vendedor_recebe_o_aviso_uma_vez_por_janela(
    db_url: str, session: AsyncSession, redis_pool: ArqRedis, prefixo_redis: str
) -> None:
    await semear(db_url)
    lead_id, conversa_id, _ = await _registrar(session, "ext-vigia-4")
    await session.execute(update(Lead).where(Lead.id == lead_id).values(dono="vendedor"))
    await session.commit()
    primeira = (
        await session.execute(select(Mensagem.id).where(Mensagem.id_externo == "ext-vigia-4"))
    ).scalar_one()
    canal = CanalEmMemoria()
    vigia = _vigia(session, canal, redis_pool, prefixo_redis)

    await vigia(conversa_id, primeira)
    assert canal.textos == [AVISO_VENDEDOR]
    estado = await RepositorioAtendimentoSql(session).obter(LOJA_DEMO_ID, lead_id)
    assert estado.aviso_vendedor_em is not None

    # outra mensagem do cliente logo depois, sem resposta: dentro da janela de 10 min, nada
    repo = RepositorioConversasSql(session)
    assert await repo.registrar_entrada(conversa_id, _msg("ext-vigia-5"))
    segunda = (
        await session.execute(select(Mensagem.id).where(Mensagem.id_externo == "ext-vigia-5"))
    ).scalar_one()
    await vigia(conversa_id, segunda)
    assert canal.textos == [AVISO_VENDEDOR]
    assert len(await _eventos(session, "vigia_disparou")) == 1


async def test_trava_ocupada_devolve_falso_e_nao_envia(
    db_url: str, session: AsyncSession, redis_pool: ArqRedis, prefixo_redis: str
) -> None:
    await semear(db_url)
    _, conversa_id, _ = await _registrar(session, "ext-vigia-6")
    mensagem_id = (
        await session.execute(select(Mensagem.id).where(Mensagem.id_externo == "ext-vigia-6"))
    ).scalar_one()
    outra = TravaRedis(redis_pool, prefixo=prefixo_redis)
    assert await outra.adquirir(conversa_id, 30.0)  # uma rodada da IA esta rodando
    canal = CanalEmMemoria()

    vigia = _vigia(session, canal, redis_pool, prefixo_redis)
    assert await vigia(conversa_id, mensagem_id) is False
    assert canal.enviadas == []

    await outra.liberar(conversa_id)
    assert await vigia(conversa_id, mensagem_id) is True
    assert canal.textos == [MENSAGEM_VIGIA]


async def test_ponta_a_ponta_com_worker_arq_em_burst(
    db_url: str,
    session: AsyncSession,
    factory: async_sessionmaker[AsyncSession],
    redis_pool: ArqRedis,
    prefixo_redis: str,
) -> None:
    await semear(db_url)
    _, conversa_id, msg = await _registrar(session, "ext-vigia-7")
    fila = f"{prefixo_redis}fila"
    gancho = AgendarVigia(
        localizar=LocalizadorEntradaSql(factory),
        agendador=AgendadorVigiaArq(lambda: redis_pool, prefixo=prefixo_redis, nome_fila=fila),
        vigia_segundos=0.5,
    )
    await gancho(conversa_id, msg)
    canal = CanalEmMemoria()

    async def vigia_job(ctx: dict[str, object], conversa: str, mensagem: str) -> None:
        async with factory() as s:
            await _vigia(s, canal, redis_pool, prefixo_redis)(UUID(conversa), UUID(mensagem))

    worker = Worker(
        functions=[func(vigia_job, name="vigia", keep_result=0)],
        redis_pool=redis_pool,
        queue_name=fila,
        burst=True,
        poll_delay=0.05,
        handle_signals=False,
    )
    await worker.main()  # burst: roda ate os jobs adiados esvaziarem

    assert canal.textos == [MENSAGEM_VIGIA]
    assert len(await _eventos(session, "vigia_disparou")) == 1
