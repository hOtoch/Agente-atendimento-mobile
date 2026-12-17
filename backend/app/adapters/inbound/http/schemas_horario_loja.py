"""Schemas da API do horario de funcionamento da loja (grade)."""

from __future__ import annotations

from datetime import time

from pydantic import BaseModel, Field, field_serializer


class DiaHorarioLojaSchema(BaseModel):
    aberto: bool
    inicio: time | None = None
    """Abertura do dia (`HH:MM`, hora de Brasilia); `null` com o dia fechado."""
    fim: time | None = None
    """Fechamento, depois da abertura e no mesmo dia; `null` com o dia fechado."""

    @field_serializer("inicio", "fim")
    def _hora(self, valor: time | None) -> str | None:
        return None if valor is None else valor.strftime("%H:%M")


class HorarioLojaEntradaSchema(BaseModel):
    dias: list[DiaHorarioLojaSchema] = Field(default_factory=list)
    """7 dias, segunda a domingo; ao menos um aberto."""
    observacao: str = ""
    """Ate 200 caracteres, ex. `Feriados: fechado`."""


class HorarioLojaSchema(HorarioLojaEntradaSchema):
    cadastrado: bool
    """`false`: a loja ainda nao tem grade; `dias` traz uma de exemplo para editar."""
    texto_antigo: str | None = None
    """O texto livre de antes (so quando nao ha grade e a loja tinha um), para ela refazer."""
