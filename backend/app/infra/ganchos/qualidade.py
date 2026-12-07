"""Rotina diaria da qualidade da IA (spec 013, T3): o executor do `analisar_qualidade_cron`.

Roda as 04h de Brasilia (07h UTC): analisa o dia ANTERIOR em `America/Sao_Paulo` (calculado a
partir do relogio, sem depender do fuso do servidor) e depois apaga o que passou de
`QUALIDADE_DIAS`. Nenhuma LLM: as checagens sao codigo.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.qualidade_gravacao import GravacaoQualidadeSql
from app.application.qualidade.analisar import GravacaoQualidade
from app.infra import composicao
from app.infra.settings import Settings

log = logging.getLogger(__name__)

FUSO = ZoneInfo("America/Sao_Paulo")


def hoje_em_brasilia(agora: datetime) -> date:
    return agora.astimezone(FUSO).date()


def ontem_em_brasilia(agora: datetime) -> date:
    return hoje_em_brasilia(agora) - timedelta(days=1)


def criar_rotina(
    analisar: Callable[[date], Awaitable[int]],
    gravacao: GravacaoQualidade,
    *,
    dias: int,
    agora: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> Callable[[], Awaitable[int]]:
    """`executar()`: analisa ontem (Brasilia) e limpa o que e anterior a `hoje - dias`.
    Devolve quantas conversas analisou; a limpeza roda mesmo se a analise falhar."""

    async def executar() -> int:
        instante = agora()
        dia = ontem_em_brasilia(instante)
        try:
            analisadas = await analisar(dia)
        finally:
            apagadas = await gravacao.apagar_anteriores_a(
                hoje_em_brasilia(instante) - timedelta(days=dias)
            )
            if apagadas:
                log.info("limpeza da qualidade: %s conversa(s) com mais de %s dias", apagadas, dias)
        log.info("qualidade da IA: %s conversa(s) analisada(s) em %s", analisadas, dia)
        return analisadas

    return executar


def criar_rotina_diaria(
    factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    agora: Callable[[], datetime] = composicao.agora_utc,
) -> Callable[[], Awaitable[int]]:
    """A rotina real do worker (Postgres)."""
    return criar_rotina(
        composicao.criar_analise_de_qualidade(factory, settings),
        GravacaoQualidadeSql(factory),
        dias=settings.qualidade_dias,
        agora=agora,
    )
