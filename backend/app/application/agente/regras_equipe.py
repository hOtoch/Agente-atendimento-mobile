"""Leitura das regras da equipe no turno (spec 033, SCRUM-196).

A porta de leitura do agente: so os textos, na ordem de criacao. Quem grava e edita as regras
e `application/regras_equipe`. A leitura e feita a cada turno (como a config da loja), por isso a
regra criada ou apagada vale na proxima mensagem; falha de leitura nunca derruba o turno.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

log = logging.getLogger(__name__)


class LeitorRegrasEquipe(Protocol):
    async def textos(self, loja_id: UUID) -> Sequence[str]:
        """Os textos das regras da loja, da mais antiga para a mais nova."""
        ...


async def ler_regras(leitor: LeitorRegrasEquipe | None, loja_id: UUID) -> tuple[str, ...]:
    """As regras da loja; sem leitor ou se a leitura falhar, sem regras (o agente segue igual)."""
    if leitor is None:
        return ()
    try:
        return tuple(await leitor.textos(loja_id))
    except Exception:
        log.exception("falha ao ler as regras da equipe da loja %s", loja_id)
        return ()
