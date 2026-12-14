"""Aviso ao vendedor quando o cliente escreve com a IA fora do horario (spec 034).

O turno grava o evento `ia_fora_do_horario` (payload `avisou`) a cada lote calado; o aviso sai
uma vez por periodo fechado, e quem diz se ja saiu e esta porta de leitura dos eventos.
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol
from uuid import UUID


class LeituraAvisoForaDoHorario(Protocol):
    async def ja_avisou_desde(self, loja_id: UUID, lead_id: UUID, desde: datetime) -> bool:
        """Ha evento `ia_fora_do_horario` com `avisou=true` do lead criado depois de `desde`
        (UTC)? Nao-sensivel a fuso: `desde` vem em UTC com fuso."""
        ...
