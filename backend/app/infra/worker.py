"""Worker arq. Comando (a partir de backend/): `uv run arq app.infra.worker.WorkerSettings`.

`processar_conversa` aplica o debounce e a trava (`ProcessarQuandoQuieto`) e chama o hook
`ctx["processar"]`: por padrao o `ProcessarConversa` real (`composicao.criar_processador`);
testes injetam o proprio hook (ex.: com FakeLLM) em `ctx` antes do startup.

`followup_cron` (a cada 5 min) manda o follow-up automatico aos leads parados via o hook
`ctx["followup"]` (por padrao `composicao.criar_followups`, montado na primeira rodada).

`sincronizar_erp_cron` (a cada 5 min) sincroniza o estoque das lojas com ERP ativo cujo intervalo
venceu, via `ctx["sincronizar_erp"]` (por padrao `composicao.criar_sincronizador_erp`).

`vigia_job(conversa_id, mensagem_id)` (M13, #98) confere se a mensagem do cliente foi respondida,
via `ctx["vigia"]` (por padrao `ganchos.vigia.criar_job`); `limpar_rastros_cron` (M13, #108)
apaga os rastros vencidos, via `ctx["limpar_rastros"]` (por padrao
`ganchos.rastro.criar_limpeza`). Ambos comecam no-op.

`ler_perfil_atendimento(versao_id)` (M18, #184) le as conversas de uma versao do perfil de
atendimento e a leva para revisao, via `ctx["ler_perfil"]` (por padrao
`perfil_atendimento.criar_leitor_perfil_padrao`, com o LLM configurado). Sem nova tentativa
(`max_tries=1`): a chamada ao LLM e paga e a versao ja vira `falha_leitura` em caso de erro.
"""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from arq import cron
from arq.connections import RedisSettings
from arq.worker import func

from app.adapters.outbound.barramento.redis import BarramentoRedis
from app.adapters.outbound.db.session import criar_engine, criar_session_factory
from app.application.agendamento import ProcessarQuandoQuieto
from app.infra.composicao import (
    criar_agendador,
    criar_followups,
    criar_gancho_handoff,
    criar_processador,
    criar_sincronizador_erp,
)
from app.infra.fila import FUNCAO_PROCESSAR, RelogioParede, TravaRedis
from app.infra.ganchos import rastro as ganchos_rastro
from app.infra.ganchos import vigia as ganchos_vigia
from app.infra.perfil_atendimento import (
    FUNCAO_LER_PERFIL,
    TIMEOUT_LER_PERFIL_S,
    criar_leitor_perfil_padrao,
)
from app.infra.settings import get_settings

log = logging.getLogger(__name__)


async def iniciar(ctx: dict[str, Any]) -> None:
    """Monta o caso de uso. `ctx["processar"]` ja presente substitui o orquestrador real."""
    settings = get_settings()
    redis = ctx["redis"]
    if "processar" not in ctx:
        engine = criar_engine(settings.database_url)
        ctx["engine"] = engine
        factory = criar_session_factory(engine)
        ctx["factory"] = factory
        barramento = BarramentoRedis(redis)
        ctx["processar"] = criar_processador(
            factory,
            redis=redis,
            settings=settings,
            barramento=barramento,
            aviso_handoff=criar_gancho_handoff(
                factory, redis=redis, barramento=barramento, settings=settings
            ),
        )
    ctx["caso"] = ProcessarQuandoQuieto(
        agendador=criar_agendador(redis, settings),
        trava=TravaRedis(redis),
        relogio=RelogioParede(),
        processar=ctx["processar"],
        janela_s=settings.fila_janela_s,
        trava_ttl_s=settings.fila_trava_ttl_s,
    )


async def followup_cron(ctx: dict[str, Any]) -> int:
    """Rodada do follow-up automatico. Devolve quantas mensagens enviou."""
    if "followup" not in ctx:
        settings = get_settings()
        if "factory" not in ctx:
            engine = criar_engine(settings.database_url)
            ctx["engine"] = engine
            ctx["factory"] = criar_session_factory(engine)
        ctx["followup"] = criar_followups(ctx["factory"], redis=ctx["redis"], settings=settings)
    enviados: int = await ctx["followup"]()
    if enviados:
        log.info("follow-up automatico: %s mensagem(ns) enviada(s)", enviados)
    return enviados


async def sincronizar_erp_cron(ctx: dict[str, Any]) -> int:
    """Rodada da sincronizacao do estoque do ERP. Devolve quantas lojas sincronizou."""
    if "sincronizar_erp" not in ctx:
        settings = get_settings()
        if "factory" not in ctx:
            engine = criar_engine(settings.database_url)
            ctx["engine"] = engine
            ctx["factory"] = criar_session_factory(engine)
        ctx["sincronizar_erp"] = criar_sincronizador_erp(ctx["factory"])
    sincronizadas: int = await ctx["sincronizar_erp"]()
    if sincronizadas:
        log.info("sincronizacao do ERP: %s loja(s) sincronizada(s)", sincronizadas)
    return sincronizadas


def _garantir_factory(ctx: dict[str, Any]) -> None:
    if "factory" not in ctx:
        engine = criar_engine(get_settings().database_url)
        ctx["engine"] = engine
        ctx["factory"] = criar_session_factory(engine)


async def vigia_job(ctx: dict[str, Any], conversa_id: str, mensagem_id: str) -> None:
    """Vigia do silencio da IA para uma mensagem do cliente (agendado pelo gancho pos-registro)."""
    if "vigia" not in ctx:
        _garantir_factory(ctx)
        ctx["vigia"] = ganchos_vigia.criar_job(ctx["factory"], get_settings())
    await ctx["vigia"](UUID(conversa_id), UUID(mensagem_id))


async def limpar_rastros_cron(ctx: dict[str, Any]) -> int:
    """Limpeza diaria dos rastros de turno vencidos. Devolve quantos apagou."""
    if "limpar_rastros" not in ctx:
        _garantir_factory(ctx)
        ctx["limpar_rastros"] = ganchos_rastro.criar_limpeza(ctx["factory"], get_settings())
    apagados: int = await ctx["limpar_rastros"]()
    if apagados:
        log.info("limpeza do rastro: %s rastro(s) apagado(s)", apagados)
    return apagados


async def ler_perfil_atendimento(ctx: dict[str, Any], versao_id: str) -> None:
    """Le as conversas anonimizadas de uma versao do perfil e a leva para revisao."""
    if "ler_perfil" not in ctx:
        _garantir_factory(ctx)
        ctx["ler_perfil"] = criar_leitor_perfil_padrao(ctx["factory"], get_settings())
    await ctx["ler_perfil"](UUID(versao_id))


async def encerrar(ctx: dict[str, Any]) -> None:
    engine = ctx.get("engine")
    if engine is not None:
        await engine.dispose()


async def processar_conversa(ctx: dict[str, Any], conversa_id: str) -> None:
    await ctx["caso"](UUID(conversa_id))


class WorkerSettings:
    functions = [
        func(processar_conversa, name=FUNCAO_PROCESSAR, keep_result=0),
        func(vigia_job, name="vigia", keep_result=0),
        func(
            ler_perfil_atendimento,
            name=FUNCAO_LER_PERFIL,
            keep_result=0,
            timeout=TIMEOUT_LER_PERFIL_S,
            max_tries=1,
        ),
    ]
    cron_jobs = [
        cron(
            followup_cron,
            name="followup_automatico",
            minute=set(range(0, 60, 5)),
            run_at_startup=False,
            unique=True,
            keep_result=0,
            timeout=300,
        ),
        cron(
            sincronizar_erp_cron,
            name="sincronizar_estoque_erp",
            minute=set(range(0, 60, 5)),
            run_at_startup=False,
            unique=True,
            keep_result=0,
            timeout=600,
        ),
        cron(
            limpar_rastros_cron,
            name="limpar_rastros",
            hour=3,
            minute=30,
            run_at_startup=False,
            unique=True,
            keep_result=0,
            timeout=300,
        ),
    ]
    on_startup = iniciar
    on_shutdown = encerrar
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
