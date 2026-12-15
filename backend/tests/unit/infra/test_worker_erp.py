"""Worker: cron da sincronizacao do estoque do ERP (a cada 5 min, unico) e o hook injetavel."""

from __future__ import annotations

from typing import Any

import pytest

from app.infra import composicao, worker


def _job() -> Any:
    (job,) = [j for j in worker.WorkerSettings.cron_jobs if j.name == "sincronizar_estoque_erp"]
    return job


def test_cron_da_sincronizacao_esta_registrado_a_cada_5_minutos_e_e_unico() -> None:
    job = _job()
    assert job.coroutine is worker.sincronizar_erp_cron
    assert job.minute == set(range(0, 60, 5))
    assert job.run_at_startup is False
    assert job.unique is True
    assert job.timeout_s >= 300  # le varias unidades de ~20 s cada


async def test_cron_usa_o_hook_do_ctx_sem_abrir_banco() -> None:
    chamadas: list[int] = []

    async def hook() -> int:
        chamadas.append(1)
        return 2

    ctx: dict[str, Any] = {"sincronizar_erp": hook}
    assert await worker.sincronizar_erp_cron(ctx) == 2
    assert chamadas == [1]
    assert "engine" not in ctx


async def test_cron_monta_o_executor_real_uma_vez(monkeypatch: pytest.MonkeyPatch) -> None:
    montados: list[dict[str, Any]] = []

    async def executor() -> int:
        return 0

    def falso(factory: Any, **kw: Any) -> Any:
        montados.append({"factory": factory, **kw})
        return executor

    monkeypatch.setattr(worker, "criar_sincronizador_erp", falso)
    ctx: dict[str, Any] = {"redis": object()}
    try:
        assert await worker.sincronizar_erp_cron(ctx) == 0
        assert await worker.sincronizar_erp_cron(ctx) == 0
        assert len(montados) == 1
    finally:
        await worker.encerrar(ctx)


async def test_o_sincronizador_usa_as_fontes_por_loja_e_devolve_quantas_rodou(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from contextlib import asynccontextmanager
    from uuid import uuid4

    from app.application.estoque_erp import ResultadoSincronizacao

    recebidas: list[Any] = []
    sessoes: list[Any] = []

    class Sessao:
        async def rollback(self) -> None:
            return None

    @asynccontextmanager
    async def factory() -> Any:
        sessao = Sessao()
        sessoes.append(sessao)
        yield sessao

    class Caso:
        async def sincronizar_vencidas(self) -> list[ResultadoSincronizacao]:
            return [
                ResultadoSincronizacao(uuid4(), "ok", {}),
                ResultadoSincronizacao(uuid4(), "erro", {"erro": "x"}),
            ]

    def montar(session: Any, fontes: Any, *, agora: Any, fontes_taxas: Any = None) -> Caso:
        recebidas.append((session, fontes))
        return Caso()

    monkeypatch.setattr(composicao, "montar_sincronizar_estoque_erp", montar)
    fontes = object()
    sincronizar = composicao.criar_sincronizador_erp(factory, fontes=fontes)  # type: ignore[arg-type]

    assert await sincronizar() == 2
    assert recebidas == [(sessoes[0], fontes)]
