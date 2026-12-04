"""Worker: o cron do retorno da IA roda a cada minuto, e unico, e chama o hook injetado."""

from __future__ import annotations

from typing import Any

import pytest

from app.infra import worker


def test_cron_do_retorno_esta_registrado_a_cada_minuto_e_e_unico() -> None:
    (job,) = [j for j in worker.WorkerSettings.cron_jobs if j.name == "retorno_ia"]
    assert job.coroutine is worker.retorno_ia_cron
    assert job.minute is None  # todo minuto
    assert job.run_at_startup is False
    assert job.unique is True
    assert job.timeout_s >= 60


async def test_cron_usa_o_hook_do_ctx_sem_abrir_banco() -> None:
    async def hook() -> int:
        return 2

    ctx: dict[str, Any] = {"retorno_ia": hook}
    assert await worker.retorno_ia_cron(ctx) == 2
    assert "engine" not in ctx


async def test_cron_monta_o_executor_real_uma_vez(monkeypatch: pytest.MonkeyPatch) -> None:
    montados: list[dict[str, Any]] = []

    async def executor() -> int:
        return 0

    def falso(factory: Any, settings: Any, **kw: Any) -> Any:
        montados.append({"factory": factory, "settings": settings, **kw})
        return executor

    monkeypatch.setattr(worker.ganchos_retorno_ia, "criar_cron", falso)
    ctx: dict[str, Any] = {"redis": object()}
    try:
        assert await worker.retorno_ia_cron(ctx) == 0
        assert await worker.retorno_ia_cron(ctx) == 0
        assert len(montados) == 1
    finally:
        await worker.encerrar(ctx)
