"""Worker: o cron da retomada na abertura do horario da IA roda a cada minuto e e unico (034)."""

from __future__ import annotations

from typing import Any

import pytest

from app.infra import worker


def test_cron_da_retomada_esta_registrado_a_cada_minuto_e_e_unico() -> None:
    (job,) = [j for j in worker.WorkerSettings.cron_jobs if j.name == "retomada_horario"]
    assert job.coroutine is worker.retomada_horario_cron
    assert job.minute is None  # todo minuto
    assert job.run_at_startup is False
    assert job.unique is True
    assert job.timeout_s >= 60


async def test_cron_usa_o_hook_do_ctx_sem_abrir_banco() -> None:
    async def hook() -> int:
        return 4

    ctx: dict[str, Any] = {"retomada_horario": hook}
    assert await worker.retomada_horario_cron(ctx) == 4
    assert "engine" not in ctx


async def test_cron_monta_o_executor_real_uma_vez(monkeypatch: pytest.MonkeyPatch) -> None:
    montados: list[dict[str, Any]] = []

    async def executor() -> int:
        return 0

    def falso(factory: Any, **kw: Any) -> Any:
        montados.append({"factory": factory, **kw})
        return executor

    monkeypatch.setattr(worker, "criar_retomada_horario", falso)
    ctx: dict[str, Any] = {"redis": object()}
    try:
        assert await worker.retomada_horario_cron(ctx) == 0
        assert await worker.retomada_horario_cron(ctx) == 0
        assert len(montados) == 1
    finally:
        await worker.encerrar(ctx)
