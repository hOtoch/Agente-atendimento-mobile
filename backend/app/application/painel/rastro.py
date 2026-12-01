"""Leitura do rastro de turnos de um lead, para o painel (#108)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from app.application.handoff import LeadNaoEncontrado

LIMITE_PADRAO = 50


@dataclass(frozen=True, slots=True)
class TurnoRastro:
    id: UUID
    conversa_id: UUID
    rodada: int
    criado_em: datetime
    dados: dict[str, Any]
    """O JSON montado por `turno/rastro.montar_dados`."""


class LeitorRastro(Protocol):
    async def lead_existe(self, loja_id: UUID, lead_id: UUID) -> bool: ...

    async def listar(self, loja_id: UUID, lead_id: UUID, limite: int) -> list[TurnoRastro]:
        """Os `limite` turnos mais recentes do lead, em ordem cronologica."""
        ...


class ConsultarRastro:
    def __init__(self, leitor: LeitorRastro) -> None:
        self._leitor = leitor

    async def listar(
        self, loja_id: UUID, lead_id: UUID, limite: int = LIMITE_PADRAO
    ) -> list[TurnoRastro]:
        if not await self._leitor.lead_existe(loja_id, lead_id):
            raise LeadNaoEncontrado(lead_id)
        return await self._leitor.listar(loja_id, lead_id, limite)
