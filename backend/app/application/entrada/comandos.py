"""Preprocessador de entrada: `/reset` e `/ia` do cliente (primeiro da cadeia).

Intercepta ANTES de registrar e de agendar o agente: o comando nunca chega ao LLM nem vira
mensagem do cliente. A resposta ao cliente sai daqui (`responder`), pelo canal da mensagem; por
isso devolve `Interceptada(resposta=None)` (o `responder_interceptada` do `ReceberMensagem` nao
e necessario). Com a opcao da loja desligada, o texto segue como mensagem comum. Com `guarda` e
a loja ainda nao liberada (fora do simulador) tambem: nada e executado nem respondido.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from uuid import UUID

from app.application.canal import MensagemEntrada, TipoMensagem
from app.application.comandos_cliente import RESPOSTA_FALHA
from app.application.entrada import Interceptada, PreprocessadorEntrada
from app.application.onboarding.guarda import GuardaLiberacao
from app.domain.comandos import ComandoCliente, comando_do_cliente

log = logging.getLogger(__name__)


def criar_preprocessador(
    *,
    ativos: Callable[[UUID], Awaitable[bool]],
    executar: Callable[[MensagemEntrada, ComandoCliente], Awaitable[str]],
    responder: Callable[[MensagemEntrada, str], Awaitable[None]],
    guarda: GuardaLiberacao | None = None,
) -> PreprocessadorEntrada:
    async def processar(msg: MensagemEntrada) -> MensagemEntrada | Interceptada:
        if msg.tipo is not TipoMensagem.TEXTO:
            return msg
        comando = comando_do_cliente(msg.texto)
        if comando is None or not await ativos(msg.loja_id):
            return msg
        if guarda is not None and not await guarda.ia_liberada(
            msg.loja_id, msg.canal, msg.remetente
        ):
            return msg  # loja nao liberada: o comando nao roda nem e respondido, so e gravado
        try:
            resposta = await executar(msg, comando)
        except Exception:
            log.exception("falha ao executar o comando %s do cliente", comando.value)
            resposta = RESPOSTA_FALHA
        try:
            await responder(msg, resposta)
        except Exception:
            log.exception("falha ao responder o comando %s do cliente", comando.value)
        return Interceptada(resposta=None)

    return processar
