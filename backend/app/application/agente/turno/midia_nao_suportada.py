"""Gancho `midia_nao_suportada` (spec 031, T2): video, localizacao ou contato vai ao vendedor.

O canal grava essas mensagens como texto-marcador (`domain/midia`). Quando qualquer entrada do
cliente neste turno e um deles e a IA atende, o codigo (nao o LLM) transfere: o motivo e
`midia_nao_suportada` (`forcar_handoff`) e o cliente recebe a frase fixa (`resposta_direta`, sem
chamar o LLM). Figurinha e reacao nao passam por aqui: seguem o turno normal (a IA cumprimenta).
Roda primeiro entre os ganchos de entrada: a resposta direta encerra a cadeia.
"""

from __future__ import annotations

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada
from app.domain.metricas import MOTIVO_MIDIA_NAO_SUPORTADA
from app.domain.midia import AcaoMidia, acao_para_midia, ler_marcador

MSG_MIDIA_NAO_SUPORTADA = "Vou chamar alguém da equipe pra ver isso com você."


async def processar(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    if estado.handoff_solicitado or not ctx.textos:
        return ResultadoEntrada(estado=estado)
    if not any(_transfere(texto) for texto in ctx.textos):
        return ResultadoEntrada(estado=estado)
    return ResultadoEntrada(
        estado=estado,
        forcar_handoff=MOTIVO_MIDIA_NAO_SUPORTADA,
        resposta_direta=MSG_MIDIA_NAO_SUPORTADA,
    )


def _transfere(texto: str) -> bool:
    tipo = ler_marcador(texto)
    # o turno so roda com a IA atendendo (dono_ia); a primeira mensagem nao muda a decisao
    return (
        tipo is not None
        and acao_para_midia(tipo, primeira_mensagem=False, dono_ia=True) is AcaoMidia.TRANSFERIR
    )
