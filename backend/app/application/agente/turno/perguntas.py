"""Perguntas abertas do cliente (FAQ). No-op ate a #107.

`antes` roda antes do LLM; `depois`, sobre o texto final (a FAQ que faltou).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada, SaidaProcessada


async def antes(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    return ResultadoEntrada(estado=estado)


async def depois(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    return SaidaProcessada(texto=texto)
