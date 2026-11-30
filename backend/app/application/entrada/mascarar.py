"""Mascara dados sensiveis antes de registrar a mensagem. No-op ate a #99."""

from __future__ import annotations

from app.application.canal import MensagemEntrada
from app.application.entrada import Interceptada


async def processar(msg: MensagemEntrada) -> MensagemEntrada | Interceptada:
    return msg
