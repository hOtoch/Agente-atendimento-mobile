"""Pedido de falar com uma pessoa. No-op ate a #98."""

from __future__ import annotations

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada


async def processar(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    return ResultadoEntrada(estado=estado)
