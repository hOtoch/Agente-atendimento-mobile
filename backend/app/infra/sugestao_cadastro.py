"""Montagem da sugestao dos pendentes do cadastro do ERP para o cron do worker (spec 042)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.cadastro_erp import RepositorioCadastroErpSql
from app.adapters.outbound.llm.sugeridor_cadastro import SugeridorCadastroLLM
from app.application.sugerir_cadastro import SugerirPendentes
from app.infra.llm import criar_llm_cadastro
from app.infra.relogio import RelogioParedeSistema
from app.infra.settings import Settings


def criar_sugestao_cadastro_erp(
    factory: async_sessionmaker[AsyncSession], *, settings: Settings
) -> Callable[[], Awaitable[int]]:
    """`sugerir()` do cron: uma sessao nova por rodada; devolve quantas sugestoes gravou."""
    sugeridor = SugeridorCadastroLLM(criar_llm_cadastro(settings))

    async def sugerir() -> int:
        async with factory() as session:
            caso = SugerirPendentes(
                RepositorioCadastroErpSql(session),
                sugeridor,
                teto_diario=settings.cadastro_erp_teto_diario,
                relogio=RelogioParedeSistema(),
                commit=session.commit,
            )
            try:
                return await caso.executar()
            except BaseException:
                await session.rollback()
                raise

    return sugerir
