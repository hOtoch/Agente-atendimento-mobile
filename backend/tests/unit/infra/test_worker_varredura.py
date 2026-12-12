"""Worker: o cron da varredura de mensagens sem resposta roda a cada minuto e e unico."""

from __future__ import annotations

from typing import Any

import pytest

from app.infra import worker


def test_cron_da_varredura_esta_registrado_a_cada_minuto_e_e_unico() -> None:
    (job,) = [j for j in worker.WorkerSettings.cron_jobs if j.name == "varredura_sem_resposta"]
    assert job.coroutine is worker.varredura_sem_resposta_cron
    assert job.minute is None  # todo minuto
    assert job.run_at_startup is False
    assert job.unique is True
    assert job.timeout_s >= 60


async def test_cron_usa_o_hook_do_ctx_sem_abrir_banco() -> None:
    async def hook() -> int:
        return 3

    ctx: dict[str, Any] = {"varredura_sem_resposta": hook}
    assert await worker.varredura_sem_resposta_cron(ctx) == 3
    assert "engine" not in ctx


async def test_cron_monta_o_executor_real_uma_vez_com_a_recuperacao_do_worker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    montados: list[dict[str, Any]] = []

    async def executor() -> int:
        return 0

    def falso(factory: Any, **kw: Any) -> Any:
        montados.append({"factory": factory, **kw})
        return executor

    monkeypatch.setattr(worker, "criar_varredura_sem_resposta", falso)
    recuperacao = object()
    ctx: dict[str, Any] = {"redis": object(), "recuperacao": recuperacao}
    try:
        assert await worker.varredura_sem_resposta_cron(ctx) == 0
        assert await worker.varredura_sem_resposta_cron(ctx) == 0
        assert len(montados) == 1
        assert montados[0]["recuperacao"] is recuperacao  # a mesma regra do job
    finally:
        await worker.encerrar(ctx)


async def test_cron_sem_recuperacao_no_ctx_deixa_a_composicao_montar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`ctx["recuperacao"]` so existe quando o processar real foi montado."""
    montados: list[dict[str, Any]] = []

    async def executor() -> int:
        return 0

    def falso(factory: Any, **kw: Any) -> Any:
        montados.append(kw)
        return executor

    monkeypatch.setattr(worker, "criar_varredura_sem_resposta", falso)
    ctx: dict[str, Any] = {"redis": object()}
    try:
        await worker.varredura_sem_resposta_cron(ctx)
        assert montados[0]["recuperacao"] is None
    finally:
        await worker.encerrar(ctx)
