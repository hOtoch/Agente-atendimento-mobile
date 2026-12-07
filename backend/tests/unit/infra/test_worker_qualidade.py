"""Worker: o cron da analise de qualidade roda as 04h de Brasilia (07h UTC) e e unico."""

from __future__ import annotations

from typing import Any

import pytest

from app.infra import worker


def test_cron_da_qualidade_esta_as_7h_utc_e_e_unico() -> None:
    (job,) = [j for j in worker.WorkerSettings.cron_jobs if j.name == "analisar_qualidade"]
    assert job.coroutine is worker.analisar_qualidade_cron
    assert job.hour == 7 and job.minute == 0  # 07h UTC = 04h em Brasilia
    assert job.run_at_startup is False
    assert job.unique is True
    assert job.timeout_s >= 600


async def test_cron_usa_o_hook_do_ctx_sem_abrir_banco() -> None:
    async def hook() -> int:
        return 12

    ctx: dict[str, Any] = {"analisar_qualidade": hook}
    assert await worker.analisar_qualidade_cron(ctx) == 12
    assert "engine" not in ctx


async def test_cron_monta_a_rotina_real_uma_vez(monkeypatch: pytest.MonkeyPatch) -> None:
    montados: list[Any] = []

    async def rotina() -> int:
        return 0

    def falso(factory: Any, settings: Any, **kw: Any) -> Any:
        montados.append(factory)
        return rotina

    monkeypatch.setattr(worker.ganchos_qualidade, "criar_rotina_diaria", falso)
    ctx: dict[str, Any] = {}
    try:
        assert await worker.analisar_qualidade_cron(ctx) == 0
        assert await worker.analisar_qualidade_cron(ctx) == 0
        assert len(montados) == 1 and montados[0] is ctx["factory"]
    finally:
        await worker.encerrar(ctx)
