"""Pedido de falar com uma pessoa, detectado pelo codigo (nao depende de o modelo perceber).

Se o cliente pediu e a conversa ainda nao esta em transferencia, o turno chama o vendedor com o
motivo `pedido_do_cliente` (`forcar_handoff`); o texto da rodada avisa o cliente e, se o modelo
nao avisar, a garantia (`invariante`) manda o aviso fixo. Depois do retorno automatico da IA
(`ia_retornou`), o pedido nao transfere: marca `reavisar_vendedor` e a IA segue atendendo.
"""

from __future__ import annotations

from dataclasses import replace

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada
from app.domain.metricas import MOTIVO_PEDIDO_DO_CLIENTE
from app.domain.pedido_atendente import pede_atendente

_NOTA_JA_AVISADO = (
    "O cliente pediu uma pessoa de novo. O vendedor já foi avisado: diga isso em uma frase, "
    "não transfira e siga ajudando com o que ele perguntar."
)


async def processar(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    if estado.handoff_solicitado or not any(pede_atendente(t) for t in ctx.textos):
        return ResultadoEntrada(estado=estado)
    if estado.ia_retornou:
        # a IA voltou sozinha depois de esperar: um novo pedido nao transfere, so avisa o vendedor
        return ResultadoEntrada(
            estado=replace(estado, reavisar_vendedor=True), notas=(_NOTA_JA_AVISADO,)
        )
    return ResultadoEntrada(estado=estado, forcar_handoff=MOTIVO_PEDIDO_DO_CLIENTE)
