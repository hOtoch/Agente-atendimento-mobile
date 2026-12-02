"""Schemas Pydantic da API do onboarding guiado (separados do dominio)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.application.onboarding import EstadoOnboarding
from app.domain.onboarding import (
    Aba,
    CanalAtendimento,
    Condicao,
    Erp,
    EstadoAba,
    FaixaAtendimentos,
    FaixaTicket,
    FaixaVendedores,
    Marca,
    Objetivo,
    RespostasNegocio,
    SituacaoAgente,
)


class RespostasNegocioSchema(BaseModel):
    """Respostas de "Sobre o seu negocio". Tudo opcional: salvar parcial e permitido."""

    atendimentos_mes: FaixaAtendimentos | None = None
    vendedores: FaixaVendedores | None = None
    condicao: Condicao | None = None
    marcas: list[Marca] = Field(default_factory=list)
    aceita_troca: bool | None = None
    ticket_medio: FaixaTicket | None = None
    erp: Erp | None = None
    erp_outro: str | None = None
    canais: list[CanalAtendimento] = Field(default_factory=list)
    objetivos: list[Objetivo] = Field(default_factory=list)
    desafio: str | None = None

    def para_dominio(self) -> RespostasNegocio:
        return RespostasNegocio(
            atendimentos_mes=self.atendimentos_mes,
            vendedores=self.vendedores,
            condicao=self.condicao,
            marcas=frozenset(self.marcas),
            aceita_troca=self.aceita_troca,
            ticket_medio=self.ticket_medio,
            erp=self.erp,
            erp_outro=self.erp_outro,
            canais=frozenset(self.canais),
            objetivos=frozenset(self.objetivos),
            desafio=self.desafio,
        )

    @classmethod
    def de_dominio(cls, r: RespostasNegocio) -> RespostasNegocioSchema:
        return cls(
            atendimentos_mes=r.atendimentos_mes,
            vendedores=r.vendedores,
            condicao=r.condicao,
            marcas=sorted(r.marcas),
            aceita_troca=r.aceita_troca,
            ticket_medio=r.ticket_medio,
            erp=r.erp,
            erp_outro=r.erp_outro,
            canais=sorted(r.canais),
            objetivos=sorted(r.objetivos),
            desafio=r.desafio,
        )


class AdiadasIn(BaseModel):
    abas: list[Aba]


class EstadoAbaSchema(BaseModel):
    aba: Aba
    completa: bool
    adiada: bool
    adiavel: bool
    pendencias: list[str]

    @classmethod
    def de_dominio(cls, a: EstadoAba) -> EstadoAbaSchema:
        return cls(
            aba=a.aba,
            completa=a.completa,
            adiada=a.adiada,
            adiavel=a.adiavel,
            pendencias=list(a.pendencias),
        )


class EstadoOnboardingSchema(BaseModel):
    situacao: SituacaoAgente
    enviado_em: datetime | None
    abas: list[EstadoAbaSchema]
    concluidas: int
    total: int
    pode_enviar: bool
    pendencias_envio: list[str]
    negocio: RespostasNegocioSchema
    negocio_editavel: bool

    @classmethod
    def de_dominio(cls, e: EstadoOnboarding) -> EstadoOnboardingSchema:
        return cls(
            situacao=e.situacao,
            enviado_em=e.enviado_em,
            abas=[EstadoAbaSchema.de_dominio(a) for a in e.abas],
            concluidas=e.concluidas,
            total=e.total,
            pode_enviar=e.pode_enviar,
            pendencias_envio=list(e.pendencias_envio),
            negocio=RespostasNegocioSchema.de_dominio(e.negocio),
            negocio_editavel=e.negocio_editavel,
        )


class SessaoSimuladorSchema(BaseModel):
    sessao: str
