"""Registro do cliente (novo, retorno, nome e tratamento). No-op ate a #100."""

from __future__ import annotations

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada


async def processar(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    return ResultadoEntrada(estado=estado)
