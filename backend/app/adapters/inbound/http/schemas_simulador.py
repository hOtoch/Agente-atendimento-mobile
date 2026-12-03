"""Schemas da rota de depuracao do Simulador (#161). Dinheiro (`custo_usd`) trafega como string."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.adapters.inbound.http.schemas_painel import DetalheLeadSchema
from app.adapters.inbound.http.schemas_rastro import TurnoRastroSchema
from app.application.simulador.depuracao import Depuracao, ResumoRastro


class ResumoRastroSchema(BaseModel):
    rodadas: int
    custo_usd: str = Field(description="US$ somados, com 6 casas.")
    custo_parcial: bool = Field(
        description="True se alguma chamada ao LLM ficou sem custo (modelo sem preco)."
    )
    tokens_entrada: int
    tokens_saida: int

    @classmethod
    def de(cls, r: ResumoRastro) -> ResumoRastroSchema:
        return cls(
            rodadas=r.rodadas,
            custo_usd=f"{r.custo_usd:f}",
            custo_parcial=r.custo_parcial,
            tokens_entrada=r.tokens_entrada,
            tokens_saida=r.tokens_saida,
        )


class DepuracaoSchema(BaseModel):
    lead_id: UUID | None = Field(None, description="Nulo ate a primeira mensagem da sessao.")
    detalhe: DetalheLeadSchema | None = None
    estado: dict[str, Any] | None = Field(None, description="`EstadoAtendimento` bruto do lead.")
    turnos: list[TurnoRastroSchema] = Field(description="Do mais recente ao mais antigo.")
    resumo: ResumoRastroSchema

    @classmethod
    def de(cls, d: Depuracao) -> DepuracaoSchema:
        return cls(
            lead_id=d.lead_id,
            detalhe=None if d.detalhe is None else DetalheLeadSchema.de(d.detalhe),
            estado=d.estado,
            turnos=[TurnoRastroSchema.de(t) for t in d.turnos],
            resumo=ResumoRastroSchema.de(d.resumo),
        )
