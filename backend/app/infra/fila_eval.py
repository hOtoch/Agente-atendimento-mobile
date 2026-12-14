"""Fila arq da rodada do eval (spec 036): enfileira o job `executar_rodada_eval`.

- `FilaEvalArq` implementa `FilaEval`; o job id leva a rodada (o arq ignora repetido).
- `FilaEvalAposCommit` segura o enfileiramento ate a rota comitar: o worker nunca pode pegar o
  job antes de a rodada existir no banco.
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from arq.connections import ArqRedis

from app.application.eval_curadoria import FilaEval

FUNCAO_EXECUTAR_RODADA_EVAL = "executar_rodada_eval"


class FilaEvalArq:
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

    async def enfileirar(self, rodada_id: UUID) -> None:
        await self._redis().enqueue_job(
            FUNCAO_EXECUTAR_RODADA_EVAL,
            str(rodada_id),
            _job_id=f"{self._prefixo}eval-rodada:{rodada_id}",
            _queue_name=self._nome_fila,
        )


class FilaEvalAposCommit:
    """`FilaEval` que so enfileira em `liberar()`, chamado depois do commit."""

    def __init__(self, fila: FilaEval) -> None:
        self._fila = fila
        self._pendentes: list[UUID] = []

    async def enfileirar(self, rodada_id: UUID) -> None:
        self._pendentes.append(rodada_id)

    async def liberar(self) -> None:
        pendentes, self._pendentes = self._pendentes, []
        for rodada_id in pendentes:
            await self._fila.enfileirar(rodada_id)
