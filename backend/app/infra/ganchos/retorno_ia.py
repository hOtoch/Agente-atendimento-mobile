"""Fabrica do retorno automatico da IA (dono: #222): o executor do `retorno_ia_cron` do worker.

`criar_cron` devolve `executar() -> int`: le as conversas candidatas (vendedor calado alem do prazo
da loja) e roda o `RetornarIA` de cada uma, sobre uma sessao NOVA por conversa, com o Redis, os
canais, a trava da conversa e o handoff reais (como o `vigia`). Para o retorno `CALADO` (opcao B)
monta tambem o redator da retomada (LLM, voz da loja) e o envio pelo canal da conversa. Uma
conversa que falha so vira log: as outras seguem e o proximo minuto tenta de novo. Devolve quantas
conversas tratou (as que encontraram a trava ocupada ficam de fora).
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Mapping
from uuid import UUID

from arq.connections import ArqRedis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.barramento.painel import PublicadorPainelBarramento
from app.adapters.outbound.barramento.redis import BarramentoRedis
from app.adapters.outbound.db.leitor_regras_equipe import LeitorRegrasEquipePorFabrica
from app.adapters.outbound.db.perfil_atendimento import LeitorPerfilAtivoPorFabrica
from app.adapters.outbound.db.processamento import RegistroEventosSql, RepositorioProcessamentoSql
from app.adapters.outbound.db.retorno_ia import LeituraRetornoSql
from app.adapters.outbound.db.transcricao import RepositorioTranscricaoSql
from app.application.agendamento import AgendadorConversas, TravaConversa
from app.application.canal import Canal, CanalPort
from app.application.handoff import AoSolicitarHandoff
from app.application.llm import LLMPort
from app.application.retorno_ia import RetornarIA
from app.infra.fila import TravaRedis
from app.infra.llm import criar_llm
from app.infra.settings import Settings
from app.infra.simulador import PREFIXO_SIMULADOR

log = logging.getLogger(__name__)


def criar_cron(
    factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    redis: ArqRedis,
    llm: LLMPort | None = None,
    aviso_handoff: AoSolicitarHandoff | None = None,
    agendador: AgendadorConversas | None = None,
    trava: TravaConversa | None = None,
    canais: Mapping[Canal, CanalPort] | None = None,
    prefixo_simulador: str = PREFIXO_SIMULADOR,
) -> Callable[[], Awaitable[int]]:
    """`executar()` do `retorno_ia_cron`. `llm`, `aviso_handoff`, `agendador`, `trava` e `canais`
    so para testes (por padrao: LLM, WhatsApp, fila, trava e canais reais)."""
    # import tardio: a composicao importa os ganchos
    from app.infra import composicao

    barramento = BarramentoRedis(redis)
    painel = PublicadorPainelBarramento(barramento)
    llm = llm or criar_llm(settings)
    aviso = aviso_handoff or composicao.criar_gancho_handoff(
        factory, redis=redis, barramento=barramento, settings=settings
    )
    agendador = agendador or composicao.criar_agendador(redis, settings)
    trava = trava or TravaRedis(redis, prefixo=composicao.PREFIXO_FILA)
    canais = canais or composicao._criar_canais(redis, barramento, settings)
    perfis_ativos = LeitorPerfilAtivoPorFabrica(factory)  # sessao curta, como a do turno
    regras = LeitorRegrasEquipePorFabrica(factory)

    async def retornar(conversa_id: UUID) -> bool:
        async with factory() as session:
            try:
                casos = composicao.montar_casos_config(session)
                caso = RetornarIA(
                    conversas=RepositorioProcessamentoSql(session),
                    leitura=LeituraRetornoSql(session),
                    handoff=composicao.montar_casos_handoff(
                        session, publicador=painel, llm=llm, aviso=aviso
                    ),
                    transcricao=RepositorioTranscricaoSql(session),
                    perfis=casos,
                    eventos=RegistroEventosSql(session),
                    agendador=agendador,
                    trava=trava,
                    canais=canais,
                    saidas=RepositorioProcessamentoSql(session),
                    redator=composicao.montar_redator_followup(
                        session,
                        llm=llm,
                        agora=composicao.agora_utc,
                        perfis=perfis_ativos,
                        regras=regras,
                    ),
                    painel=painel,
                    agora=composicao.agora_utc,
                    guarda=composicao.montar_guarda(session, redis, prefixo_simulador),
                    perfis_ativos=perfis_ativos,
                )
                return await caso(conversa_id)
            except BaseException:
                await session.rollback()
                raise

    async def executar() -> int:
        async with factory() as session:
            candidatas = await LeituraRetornoSql(session).candidatas(composicao.agora_utc())
        retornou = 0
        for _, conversa_id in candidatas:
            try:
                if await retornar(conversa_id):  # False: trava ocupada, o proximo minuto tenta
                    retornou += 1
            except Exception:
                log.exception("retorno da IA falhou (conversa %s)", conversa_id)
        return retornou

    return executar
