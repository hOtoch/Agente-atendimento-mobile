"""Contagem e tratamento dos pedidos de preco. No-op ate a #105."""

from __future__ import annotations

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada


async def processar(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    return ResultadoEntrada(estado=estado)
