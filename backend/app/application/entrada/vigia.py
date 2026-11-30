"""Depois de registrar: agenda o vigia do silencio da IA. No-op ate a #98."""

from __future__ import annotations

from uuid import UUID

from app.application.canal import MensagemEntrada


async def processar(conversa_id: UUID, msg: MensagemEntrada) -> None:
    return None
