"""Vigia do silencio da IA (stub da onda 1 do M13; a #98 preenche).

O job `vigia_job(conversa_id, mensagem_id)` do worker delega para `vigiar`.
"""

from __future__ import annotations

from uuid import UUID


async def vigiar(conversa_id: UUID, mensagem_id: UUID) -> None:
    """No-op: confere se a mensagem do cliente foi respondida (comportamento na #98)."""
    return None
