"""Worker: o job `testar_perfil_atendimento` (um por vez) e o cron `varrer_testes_perfil`."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

from app.infra import worker


def test_job_do_teste_e_o_cron_da_varredura_estao_registrados() -> None:
    nomes = {f.name for f in worker.WorkerSettings.functions}  # type: ignore[attr-defined]
    assert "testar_perfil_atendimento" in nomes
    assert "ler_perfil_atendimento" not in nomes
    (job,) = [j for j in worker.WorkerSettings.cron_jobs if j.name == "varrer_testes_perfil"]
    assert job.coroutine is worker.varrer_testes_perfil
    assert job.minute == set(range(0, 60, 10))
    assert job.run_at_startup is False and job.unique is True


async def test_job_usa_o_hook_do_ctx_sem_abrir_banco() -> None:
    recebidas: list[UUID] = []

    async def hook(versao_id: UUID) -> None:
        recebidas.append(versao_id)

    versao_id = uuid4()
    ctx: dict[str, Any] = {"testar_perfil": hook}
    await worker.testar_perfil_atendimento(ctx, str(versao_id))
    assert recebidas == [versao_id]
    assert "engine" not in ctx


class RedisFalso:
    def __init__(self) -> None:
        self.jobs: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    async def enqueue_job(self, funcao: str, *args: Any, **kw: Any) -> object:
        self.jobs.append((funcao, args, kw))
        return object()


async def test_um_teste_por_vez_por_processo() -> None:
    em_andamento = 0
    maximo = 0

    async def hook(versao_id: UUID) -> None:
        nonlocal em_andamento, maximo
        em_andamento += 1
        maximo = max(maximo, em_andamento)
        await asyncio.sleep(0.01)
        em_andamento -= 1

    ctx: dict[str, Any] = {"testar_perfil": hook, "redis": RedisFalso()}
    await asyncio.gather(*(worker.testar_perfil_atendimento(ctx, str(uuid4())) for _ in range(4)))
    assert maximo == 1
    assert isinstance(ctx["semaforo_teste_perfil"], asyncio.Semaphore)


async def test_teste_ocupado_volta_para_a_fila_sem_prender_vaga() -> None:
    """Revisao 1 do PR do M19 (2026-12-04): o segundo teste esperava no semaforo dentro do job,
    ocupando uma vaga do arq (que as conversas usam) e gastando o timeout de 30 min na espera."""
    liberar = asyncio.Event()
    rodaram: list[UUID] = []

    async def hook(versao_id: UUID) -> None:
        rodaram.append(versao_id)
        await liberar.wait()

    redis = RedisFalso()
    ctx: dict[str, Any] = {"testar_perfil": hook, "redis": redis}
    primeiro = asyncio.create_task(worker.testar_perfil_atendimento(ctx, str(uuid4())))
    await asyncio.sleep(0)
    segundo, terceiro = uuid4(), uuid4()
    try:
        # volta na hora, sem esperar o primeiro terminar
        await asyncio.wait_for(worker.testar_perfil_atendimento(ctx, str(segundo)), timeout=1)
        await asyncio.wait_for(worker.testar_perfil_atendimento(ctx, str(terceiro)), timeout=1)
    finally:
        liberar.set()
    await primeiro
    assert len(rodaram) == 1

    assert [(f, a) for f, a, _ in redis.jobs] == [
        ("testar_perfil_atendimento", (str(segundo),)),
        ("testar_perfil_atendimento", (str(terceiro),)),
    ]
    for _, _, kw in redis.jobs:
        assert kw["_defer_by"] == timedelta(seconds=worker.ESPERA_TESTE_OCUPADO_S)
    ids = [kw["_job_id"] for _, _, kw in redis.jobs]
    assert str(segundo) in ids[0] and str(terceiro) in ids[1]

    # livre de novo: o proximo roda na hora
    await worker.testar_perfil_atendimento(ctx, str(segundo))
    assert rodaram[-1] == segundo and len(redis.jobs) == 2


async def test_o_mesmo_teste_devolvido_duas_vezes_ganha_ids_diferentes() -> None:
    # o arq ignora job com id repetido: a segunda devolucao nao pode reaproveitar o id
    liberar = asyncio.Event()

    async def hook(versao_id: UUID) -> None:
        await liberar.wait()

    redis = RedisFalso()
    ctx: dict[str, Any] = {"testar_perfil": hook, "redis": redis}
    primeiro = asyncio.create_task(worker.testar_perfil_atendimento(ctx, str(uuid4())))
    await asyncio.sleep(0)
    versao = str(uuid4())
    try:
        await asyncio.wait_for(worker.testar_perfil_atendimento(ctx, versao), timeout=1)
        await asyncio.wait_for(worker.testar_perfil_atendimento(ctx, versao), timeout=1)
    finally:
        liberar.set()
    await primeiro
    ids = [kw["_job_id"] for _, _, kw in redis.jobs]
    assert len(ids) == 2 and ids[0] != ids[1]


async def test_varredura_usa_o_hook_do_ctx() -> None:
    async def hook() -> int:
        return 2

    assert await worker.varrer_testes_perfil({"varrer_testes": hook}) == 2


async def test_job_monta_o_executor_real_na_primeira_vez(monkeypatch: Any) -> None:
    montados: list[dict[str, Any]] = []

    async def executor(versao_id: UUID) -> None:
        return None

    def falso(factory: Any, **kw: Any) -> Any:
        montados.append({"factory": factory, **kw})
        return executor

    monkeypatch.setattr(worker, "criar_teste_de_perfil", falso)
    ctx: dict[str, Any] = {"redis": object()}
    try:
        await worker.testar_perfil_atendimento(ctx, str(uuid4()))
        await worker.testar_perfil_atendimento(ctx, str(uuid4()))
        assert len(montados) == 1
        assert montados[0]["redis"] is ctx["redis"]
    finally:
        await worker.encerrar(ctx)
