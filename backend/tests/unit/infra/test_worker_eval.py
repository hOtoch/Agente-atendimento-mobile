"""Worker: o job `executar_rodada_eval` (um por vez) e a retomada na subida (spec 036, EQ-244)."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.infra import worker
from app.infra.fila_eval import FUNCAO_EXECUTAR_RODADA_EVAL


class RedisFalso:
    def __init__(self) -> None:
        self.jobs: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    async def enqueue_job(self, funcao: str, *args: Any, **kw: Any) -> object:
        self.jobs.append((funcao, args, kw))
        return object()


def test_job_registrado_com_timeout_de_uma_hora_e_sem_retry() -> None:
    (job,) = [
        f
        for f in worker.WorkerSettings.functions  # type: ignore[attr-defined]
        if f.name == FUNCAO_EXECUTAR_RODADA_EVAL
    ]
    assert job.coroutine is worker.executar_rodada_eval
    assert job.timeout_s == 3600
    assert job.max_tries == 1
    assert job.keep_result_s == 0


async def test_job_chama_o_caso_de_uso_com_a_rodada() -> None:
    recebidas: list[UUID] = []

    async def hook(rodada_id: UUID) -> None:
        recebidas.append(rodada_id)

    rodada_id = uuid4()
    ctx: dict[str, Any] = {"executar_rodada_eval": hook}
    await worker.executar_rodada_eval(ctx, str(rodada_id))
    assert recebidas == [rodada_id]
    assert "engine" not in ctx


async def test_um_job_por_vez_por_processo() -> None:
    em_andamento = 0
    maximo = 0

    async def hook(rodada_id: UUID) -> None:
        nonlocal em_andamento, maximo
        em_andamento += 1
        maximo = max(maximo, em_andamento)
        await asyncio.sleep(0.01)
        em_andamento -= 1

    ctx: dict[str, Any] = {"executar_rodada_eval": hook, "redis": RedisFalso()}
    await asyncio.gather(*(worker.executar_rodada_eval(ctx, str(uuid4())) for _ in range(4)))
    assert maximo == 1


async def test_ocupado_o_job_se_devolve_a_fila_com_id_novo_e_atraso() -> None:
    liberar = asyncio.Event()
    chamadas: list[UUID] = []

    async def hook(rodada_id: UUID) -> None:
        chamadas.append(rodada_id)
        await liberar.wait()

    redis = RedisFalso()
    ctx: dict[str, Any] = {"executar_rodada_eval": hook, "redis": redis}
    primeiro = asyncio.create_task(worker.executar_rodada_eval(ctx, str(uuid4())))
    await asyncio.sleep(0)
    segunda = str(uuid4())
    try:
        await asyncio.wait_for(worker.executar_rodada_eval(ctx, segunda), timeout=1)
        await asyncio.wait_for(worker.executar_rodada_eval(ctx, segunda), timeout=1)
    finally:
        liberar.set()
    await primeiro
    assert len(chamadas) == 1
    assert [(f, a) for f, a, _ in redis.jobs] == [
        (FUNCAO_EXECUTAR_RODADA_EVAL, (segunda,)),
        (FUNCAO_EXECUTAR_RODADA_EVAL, (segunda,)),
    ]
    ids = [kw["_job_id"] for _, _, kw in redis.jobs]
    assert ids[0] != ids[1]
    assert all(
        kw["_defer_by"] == timedelta(seconds=worker.ESPERA_EVAL_OCUPADO_S) for *_, kw in redis.jobs
    )


async def test_job_monta_o_caso_de_uso_real_na_primeira_vez(monkeypatch: Any) -> None:
    montados: list[dict[str, Any]] = []

    async def executar(rodada_id: UUID) -> None:
        return None

    def falso(factory: Any, **kw: Any) -> Any:
        montados.append({"factory": factory, **kw})
        return executar

    monkeypatch.setattr(worker, "criar_executar_rodada_eval", falso)
    ctx: dict[str, Any] = {"redis": object()}
    try:
        await worker.executar_rodada_eval(ctx, str(uuid4()))
        await worker.executar_rodada_eval(ctx, str(uuid4()))
        assert len(montados) == 1
        assert montados[0]["factory"] is ctx["factory"]
    finally:
        await worker.encerrar(ctx)


async def test_subida_marca_as_interrompidas_quando_ha_factory() -> None:
    chamadas = 0

    async def marcar() -> int:
        nonlocal chamadas
        chamadas += 1
        return 1

    ctx: dict[str, Any] = {"redis": object(), "processar": _noop, "marcar_interrompidas": marcar}
    await worker.iniciar(ctx)
    assert chamadas == 1


async def test_falha_ao_marcar_as_interrompidas_nao_derruba_o_worker(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def marcar() -> int:
        raise RuntimeError("banco fora")

    ctx: dict[str, Any] = {"redis": object(), "processar": _noop, "marcar_interrompidas": marcar}
    with caplog.at_level(logging.ERROR):
        await worker.iniciar(ctx)
    assert "interrompidas" in caplog.text
    assert "caso" in ctx


async def test_subida_sem_hook_nem_factory_nao_toca_o_banco() -> None:
    ctx: dict[str, Any] = {"redis": object(), "processar": _noop}
    await worker.iniciar(ctx)
    assert "engine" not in ctx


async def _noop(conversa_id: UUID) -> None:
    return None


def test_timeout_do_job_vem_da_aplicacao_e_fica_abaixo_do_tempo_maximo() -> None:
    """O worker usa o mesmo timeout que a aplicacao usa para dizer "tempo esgotado" (EQ-252), e a
    liberacao da rodada presa so pega rodada que o worker ja desistiu."""
    from app.application.eval_curadoria import TEMPO_MAXIMO_RODANDO, TIMEOUT_JOB_RODADA
    from app.infra.worker import TIMEOUT_EXECUTAR_RODADA_EVAL_S

    assert int(TIMEOUT_JOB_RODADA.total_seconds()) == TIMEOUT_EXECUTAR_RODADA_EVAL_S
    assert TIMEOUT_JOB_RODADA < TEMPO_MAXIMO_RODANDO
