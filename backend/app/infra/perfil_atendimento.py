"""Perfil de atendimento na infra: fila arq do teste automatico, job, varredura e a consulta do
onboarding.

- `FilaTesteArq` enfileira o job `testar_perfil_atendimento` (`FilaTestePerfil`), com atraso para
  a repeticao; o job id leva a tentativa.
- `FilaTesteAposCommit` segura o enfileiramento ate a requisicao (ou o job) comitar: o worker
  nunca pode pegar o job antes de a versao existir no banco.
- `criar_executor_de_teste` monta o que o job executa: sessao nova, `CasosTestePerfil.testar`,
  commit, e so entao libera a fila. O teste (minutos) roda sem transacao aberta.
- `criar_executor_de_varredura` monta o cron que trata os testes parados.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from arq.connections import ArqRedis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.perfil_atendimento import RepositorioPerfisSql
from app.application.perfil_atendimento.casos_de_uso import CasosTestePerfil
from app.application.perfil_atendimento.portas import FilaTestePerfil, TestadorPerfil
from app.application.relogio import RelogioParedePort
from app.domain.perfil_atendimento import PerfilAtendimento, ResultadoTeste
from app.infra.relogio import RelogioParedeSistema

log = logging.getLogger(__name__)

FUNCAO_TESTAR_PERFIL = "testar_perfil_atendimento"
TIMEOUT_TESTAR_PERFIL_S = 1800


class FilaTesteArq:
    """Enfileira o teste de uma versao; o job id e a versao mais a tentativa (o arq ignora
    repetido, entao a repeticao tem id proprio)."""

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

    async def enfileirar(self, versao_id: UUID, *, atraso_s: int = 0, tentativa: int = 0) -> None:
        await self._redis().enqueue_job(
            FUNCAO_TESTAR_PERFIL,
            str(versao_id),
            _job_id=f"{self._prefixo}perfil-teste:{versao_id}:{tentativa}",
            _defer_by=timedelta(seconds=atraso_s) if atraso_s > 0 else None,
            _queue_name=self._nome_fila,
        )


class FilaTesteAposCommit:
    """`FilaTestePerfil` que so enfileira em `liberar()`, chamado depois do commit."""

    def __init__(self, fila: FilaTestePerfil) -> None:
        self._fila = fila
        self._pendentes: list[tuple[UUID, int, int]] = []

    async def enfileirar(self, versao_id: UUID, *, atraso_s: int = 0, tentativa: int = 0) -> None:
        self._pendentes.append((versao_id, atraso_s, tentativa))

    async def liberar(self) -> None:
        pendentes, self._pendentes = self._pendentes, []
        for versao_id, atraso_s, tentativa in pendentes:
            await self._fila.enfileirar(versao_id, atraso_s=atraso_s, tentativa=tentativa)


class ConsultaPerfilSql:
    """`ConsultaPerfilAtendimento`: a loja tem alguma versao (de qualquer situacao)?"""

    def __init__(self, session: AsyncSession) -> None:
        self._repo = RepositorioPerfisSql(session)

    async def tem_versao(self, loja_id: UUID) -> bool:
        return bool(await self._repo.versoes(loja_id))


class _TestadorSemTransacao:
    """Fecha a transacao de leitura da sessao antes de testar: o teste leva minutos e nao pode
    segurar conexao nem trava no banco. A escrita do resultado abre outra."""

    def __init__(self, testador: TestadorPerfil, session: AsyncSession) -> None:
        self._testador = testador
        self._session = session

    async def testar(self, perfil: PerfilAtendimento, teto_us: Decimal) -> ResultadoTeste:
        await self._session.commit()
        return await self._testador.testar(perfil, teto_us)


def criar_executor_de_teste(
    factory: async_sessionmaker[AsyncSession],
    testador: TestadorPerfil,
    fila: FilaTestePerfil,
    relogio: RelogioParedePort | None = None,
) -> Callable[[UUID], Awaitable[None]]:
    """`testar(versao_id)` do job: uma sessao por job, commit no fim e so entao a fila (a
    repeticao). Erro inesperado sobe sem gravar: a varredura trata a versao que ficar parada."""

    async def testar(versao_id: UUID) -> None:
        apos_commit = FilaTesteAposCommit(fila)
        async with factory() as session:
            casos = CasosTestePerfil(
                RepositorioPerfisSql(session),
                _TestadorSemTransacao(testador, session),
                apos_commit,
                relogio or RelogioParedeSistema(),
            )
            await casos.testar(versao_id)
            await session.commit()
        await apos_commit.liberar()

    return testar


def criar_executor_de_varredura(
    factory: async_sessionmaker[AsyncSession],
    testador: TestadorPerfil,
    fila: FilaTestePerfil,
    relogio: RelogioParedePort | None = None,
) -> Callable[[], Awaitable[int]]:
    """`varrer()` do cron: trata os testes parados e devolve quantas versoes tratou."""
    relogio = relogio or RelogioParedeSistema()

    async def varrer() -> int:
        apos_commit = FilaTesteAposCommit(fila)
        async with factory() as session:
            casos = CasosTestePerfil(RepositorioPerfisSql(session), testador, apos_commit, relogio)
            tratadas = await casos.varrer(relogio.agora())
            await session.commit()
        await apos_commit.liberar()
        return len(tratadas)

    return varrer
