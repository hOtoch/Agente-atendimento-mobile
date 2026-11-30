"""Observador da rodada: grava o rastro do turno. No-op ate a #108."""

from __future__ import annotations

from app.application.agente.turno.tipos import ContextoTurno, ResumoRodada


async def observar(ctx: ContextoTurno, resumo: ResumoRodada) -> None:
    return None
