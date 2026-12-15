"""Worker: cron da sugestao dos pendentes do cadastro do ERP (spec 042, EQ-305)."""

from __future__ import annotations

from typing import Any

import pytest

from app.infra import worker


def _job() -> Any:
    (job,) = [j for j in worker.WorkerSettings.cron_jobs if j.name == "sugerir_cadastro_erp"]
    return job


def test_cron_esta_registrado_a_cada_5_minutos_e_e_unico() -> None:
    job = _job()
    assert job.coroutine is worker.sugerir_cadastro_erp_cron
    assert job.minute == set(range(0, 60, 5))
    assert job.run_at_startup is False
    assert job.unique is True
    assert job.timeout_s == 300
    assert job.keep_result_s == 0


async def test_cron_usa_o_hook_do_ctx_sem_abrir_banco() -> None:
    chamadas: list[int] = []

    async def hook() -> int:
        chamadas.append(1)
        return 3

    ctx: dict[str, Any] = {"sugerir_cadastro_erp": hook}
    assert await worker.sugerir_cadastro_erp_cron(ctx) == 3
    assert chamadas == [1]
    assert "engine" not in ctx


async def test_cron_monta_o_executor_real_uma_vez(monkeypatch: pytest.MonkeyPatch) -> None:
    montados: list[Any] = []

    async def executor() -> int:
        return 0

    def falso(factory: Any, **kw: Any) -> Any:
        montados.append(factory)
        return executor

    monkeypatch.setattr(worker, "criar_sugestao_cadastro_erp", falso)
    ctx: dict[str, Any] = {"redis": object()}
    try:
        assert await worker.sugerir_cadastro_erp_cron(ctx) == 0
        assert await worker.sugerir_cadastro_erp_cron(ctx) == 0
        assert len(montados) == 1
    finally:
        await worker.encerrar(ctx)
