"""Comandos do cliente (ex.: reiniciar a conversa). No-op ate a #103."""

from __future__ import annotations

from app.application.canal import MensagemEntrada
from app.application.entrada import Interceptada


async def processar(msg: MensagemEntrada) -> MensagemEntrada | Interceptada:
    return msg
