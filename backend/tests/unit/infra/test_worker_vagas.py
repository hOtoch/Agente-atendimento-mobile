"""Vagas do worker: quantas conversas (jobs) ele atende ao mesmo tempo.

Teste de 2026-12-09 (simulador, 30+ conversas simultaneas): o pico foi exatamente 10, o padrao do
arq que nunca tinha sido configurado, e a fila somou ~20 s a resposta (spec 022).
"""

from __future__ import annotations

from app.infra.settings import get_settings
from app.infra.worker import WorkerSettings


def test_worker_atende_ate_40_conversas_por_padrao() -> None:
    assert WorkerSettings.max_jobs == get_settings().worker_max_jobs == 40
