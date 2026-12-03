"""Perfil de atendimento na infra: fila arq, job de leitura e a consulta do onboarding.

- `FilaLeituraArq` enfileira o job `ler_perfil_atendimento` (`FilaLeituraPerfil`).
- `FilaLeituraAposCommit` segura o enfileiramento ate a requisicao comitar: o worker nunca pode
  pegar o job antes de a versao existir no banco.
- `criar_leitor_perfil` monta o que o job executa: sessao nova, `CasosLeituraPerfil.ler`, commit.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress
from uuid import UUID

from arq.connections import ArqRedis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.perfil_atendimento import RepositorioPerfisSql
from app.adapters.outbound.llm.extrator_voz import ExtratorVozLLM
from app.application.perfil_atendimento.casos_de_uso import CasosLeituraPerfil
from app.application.perfil_atendimento.portas import ExtratorVoz, FilaLeituraPerfil
from app.infra.llm import criar_llm
from app.infra.settings import Settings, get_settings

log = logging.getLogger(__name__)

FUNCAO_LER_PERFIL = "ler_perfil_atendimento"
TIMEOUT_LER_PERFIL_S = 120


class FilaLeituraArq:
    """Enfileira a leitura de uma versao; o job id e a versao (o arq ignora repetido)."""

    def __init__(
        self,
        redis: Callable[[], ArqRedis],
        *,
        prefixo: str = "",
        nome_fila: str | None = None,
    ) -> None:
        self._redis = redis
        self._prefixo = prefixo
        self._nome_fila = nome_fila

    async def enfileirar(self, versao_id: UUID) -> None:
        await self._redis().enqueue_job(
            FUNCAO_LER_PERFIL,
            str(versao_id),
            _job_id=f"{self._prefixo}perfil:{versao_id}",
            _queue_name=self._nome_fila,
        )


class FilaLeituraAposCommit:
    """`FilaLeituraPerfil` que so enfileira em `liberar()`, chamado depois do commit da rota."""

    def __init__(self, fila: FilaLeituraPerfil) -> None:
        self._fila = fila
        self._pendentes: list[UUID] = []

    async def enfileirar(self, versao_id: UUID) -> None:
        self._pendentes.append(versao_id)

    async def liberar(self) -> None:
        pendentes, self._pendentes = self._pendentes, []
        for versao_id in pendentes:
            await self._fila.enfileirar(versao_id)


class ConsultaPerfilSql:
    """`ConsultaPerfilAtendimento`: a loja tem alguma versao (de qualquer situacao)?"""

    def __init__(self, session: AsyncSession) -> None:
        self._repo = RepositorioPerfisSql(session)

    async def tem_versao(self, loja_id: UUID) -> bool:
        return bool(await self._repo.versoes(loja_id))


def criar_leitor_perfil(
    factory: async_sessionmaker[AsyncSession], extrator: ExtratorVoz
) -> Callable[[UUID], Awaitable[None]]:
    """`ler(versao_id)` do job: uma sessao por job e commit no fim (mesmo se a leitura quebrar).

    As conversas anonimizadas sao apagadas dentro de `CasosLeituraPerfil.ler` mesmo em erro
    inesperado; por isso o commit acontece tambem nesse caso, antes de o erro subir.
    """

    async def ler(versao_id: UUID) -> None:
        async with factory() as session:
            casos = CasosLeituraPerfil(RepositorioPerfisSql(session), extrator)
            try:
                await casos.ler(versao_id)
            except BaseException:
                with suppress(Exception):
                    await session.commit()
                raise
            await session.commit()

    return ler


def criar_leitor_perfil_padrao(
    factory: async_sessionmaker[AsyncSession], settings: Settings | None = None
) -> Callable[[UUID], Awaitable[None]]:
    """O leitor real: `ExtratorVozLLM` com o LLM configurado (o mesmo do agente)."""
    return criar_leitor_perfil(factory, ExtratorVozLLM(criar_llm(settings or get_settings())))
