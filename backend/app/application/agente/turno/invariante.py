"""Garantia de que toda rodada responde ao cliente. No-op (devolve None) ate a #98."""

from __future__ import annotations

from app.application.agente.turno.tipos import ContextoTurno, ResumoRodada


async def garantir(ctx: ContextoTurno, resumo: ResumoRodada) -> str | None:
    return None
