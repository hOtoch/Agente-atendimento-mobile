"""Gancho `falha_consulta` (spec 029, T7): consulta que falhou duas vezes passa ao vendedor.

O codigo prometia retorno que ninguem cumpria ("Nao consegui ver isso agora, ja te confirmo").
Agora o executor das ferramentas repete a consulta uma vez; falhando de novo, o resultado leva
`transferir: "consulta_falhou"`. Este gancho de saida marca a transferencia (o fim da rodada a
faz pelo `CasosHandoff`, como em qualquer handoff) e garante que o cliente receba a frase do
vendedor ("Vou pedir pro vendedor confirmar isso pra voce, ele ja te chama."), nunca uma promessa
da IA. Com o vendedor ja chamado nao ha transferencia nova. Roda primeiro entre os ganchos
`depois`: os demais ja veem o handoff e nao colam pergunta nem preco por cima.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import MSG_CLIENTE_ESTOQUE
from app.application.agente.turno.tipos import ContextoTurno, SaidaProcessada
from app.domain.transferencia import MotivoTransferencia

MOTIVO = MotivoTransferencia.CONSULTA_FALHOU.value


def _falhou(resultados: Sequence[dict[str, Any]]) -> bool:
    """Alguma ferramenta falhou nas duas tentativas (vale o ultimo resultado de cada uma)."""
    ultimo: dict[str, bool] = {}
    for r in resultados:
        saida = r.get("saida")
        sinal = isinstance(saida, dict) and saida.get("transferir") == MOTIVO
        ultimo[str(r.get("nome"))] = sinal and bool(r.get("erro"))
    return any(ultimo.values())


async def processar(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    if estado.handoff_solicitado or not _falhou(resultados):
        return SaidaProcessada(texto=texto)
    if MSG_CLIENTE_ESTOQUE not in texto:
        texto = MSG_CLIENTE_ESTOQUE
    return SaidaProcessada(
        texto=texto,
        eventos=(("handoff", {"motivo": MOTIVO}),),
        estado=replace(estado, handoff_solicitado=True, motivo_handoff=MOTIVO),
    )
