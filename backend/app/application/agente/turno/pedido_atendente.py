"""Pedido de falar com uma pessoa, detectado pelo codigo (nao depende de o modelo perceber).

Se o cliente pediu e a conversa ainda nao esta em transferencia, o turno chama o vendedor com o
motivo `pedido_do_cliente` (`forcar_handoff`); o texto da rodada avisa o cliente e, se o modelo
nao avisar, a garantia (`invariante`) manda o aviso fixo.
"""

from __future__ import annotations

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada
from app.domain.metricas import MOTIVO_PEDIDO_DO_CLIENTE
from app.domain.pedido_atendente import pede_atendente


async def processar(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    if estado.handoff_solicitado or not any(pede_atendente(t) for t in ctx.textos):
        return ResultadoEntrada(estado=estado)
    return ResultadoEntrada(estado=estado, forcar_handoff=MOTIVO_PEDIDO_DO_CLIENTE)
