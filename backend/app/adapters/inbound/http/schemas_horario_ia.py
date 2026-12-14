"""Schemas da API de configuracao do horario de atendimento da IA."""

from __future__ import annotations

from datetime import time
from typing import Literal

from pydantic import BaseModel, Field, field_serializer


class DiaHorarioIaSchema(BaseModel):
    aberto: bool
    inicio: time | None = None
    """Inicio do atendimento da IA no dia (`HH:MM`, hora de Brasilia); `null` com o dia fechado."""
    fim: time | None = None
    """Fim (exclusivo), depois do inicio e no mesmo dia; `null` com o dia fechado."""

    @field_serializer("inicio", "fim")
    def _hora(self, valor: time | None) -> str | None:
        return None if valor is None else valor.strftime("%H:%M")


class HorarioIaSchema(BaseModel):
    modo: Literal["24h", "proprio"]
    """`24h`: a IA atende a qualquer hora. `proprio`: so nas faixas de `dias`."""
    dias: list[DiaHorarioIaSchema] = Field(default_factory=list)
    """7 dias, segunda a domingo; ignorado em `24h` (a resposta traz uma grade para editar)."""
