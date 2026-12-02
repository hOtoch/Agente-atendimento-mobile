"""Mascara dado de cartao antes de registrar a mensagem (o numero nunca chega ao banco, ao LLM ou
aos logs, em nenhum canal). Texto e legenda de imagem; o painel mostra o texto mascarado."""

from __future__ import annotations

from dataclasses import replace

from app.application.canal import MensagemEntrada
from app.application.entrada import Interceptada
from app.domain.guarda_entrada import mascarar_cartao


async def processar(msg: MensagemEntrada) -> MensagemEntrada | Interceptada:
    if not msg.texto:
        return msg
    mascarado = mascarar_cartao(msg.texto)
    if mascarado == msg.texto:
        return msg
    return replace(msg, texto=mascarado)
