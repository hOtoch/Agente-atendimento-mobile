"""Fabricas de ganchos (no-op), jobs do worker e stubs da onda 1 do M13."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import UUID, uuid4

from app.application.canal import Canal, MensagemEntrada, TipoMensagem
from app.infra import worker
from app.infra.ganchos import comandos, fotos, rastro, vigia
from app.infra.settings import Settings


def _msg() -> MensagemEntrada:
    return MensagemEntrada(
        loja_id=UUID(int=1),
        canal=Canal.WEBCHAT,
        id_externo="m1",
        remetente="s1",
        tipo=TipoMensagem.TEXTO,
        texto="oi",
        midia_url=None,
        recebida_em=datetime.now(UTC),
    )


async def test_fabricas_devolvem_ganchos_no_op() -> None:
    factory, settings = MagicMock(), Settings()
    msg = _msg()
    assert await comandos.criar(factory, settings)(msg) is msg
    assert await vigia.criar(factory, settings)(uuid4(), msg) is None
    assert fotos.criar(factory, settings) is None
    assert await vigia.criar_job(factory, settings)(uuid4(), uuid4()) is None
    assert await rastro.criar_limpeza(factory, settings)() == 0
    assert callable(rastro.criar(factory, settings))


async def test_vigia_job_delega_para_o_executor_do_contexto() -> None:
    chamadas: list[tuple[UUID, UUID]] = []

    async def executor(conversa_id: UUID, mensagem_id: UUID) -> None:
        chamadas.append((conversa_id, mensagem_id))

    a, b = uuid4(), uuid4()
    await worker.vigia_job({"vigia": executor}, str(a), str(b))
    assert chamadas == [(a, b)]


async def test_vigia_job_sem_executor_e_no_op() -> None:
    await worker.vigia_job({"factory": MagicMock()}, str(uuid4()), str(uuid4()))


def _contar(n: int) -> Callable[[], Awaitable[int]]:
    async def _() -> int:
        return n

    return _


async def test_limpar_rastros_cron_delega_e_e_no_op_por_padrao() -> None:
    assert await worker.limpar_rastros_cron({"limpar_rastros": _contar(3)}) == 3
    assert await worker.limpar_rastros_cron({"factory": MagicMock()}) == 0


def test_worker_registra_o_job_e_o_cron_novos() -> None:
    nomes_funcoes = {f.name for f in worker.WorkerSettings.functions}
    assert "vigia" in nomes_funcoes
    nomes_cron = {c.name for c in worker.WorkerSettings.cron_jobs}
    assert "limpar_rastros" in nomes_cron
    assert {"followup_automatico", "sincronizar_estoque_erp"} <= nomes_cron


def test_stubs_de_aplicacao_existem() -> None:
    from app.application import fotos as app_fotos
    from app.application import vigia as app_vigia

    assert hasattr(app_fotos, "RepositorioFotos")
    assert callable(app_vigia.vigiar)
