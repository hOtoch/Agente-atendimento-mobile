"""Schemas da API da equipe para a qualidade da IA (alimentam o OpenAPI e o cliente TypeScript)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.application.qualidade.consultar import (
    DetalheViolacao,
    IndicadorMetrica,
    ItemViolacao,
    PaginaViolacoes,
    PontoDia,
    ResumoQualidade,
    TrechoViolacao,
)
from app.domain.qualidade.modelos import Metrica


class MetricaResumoSchema(BaseModel):
    metrica: Metrica
    percentual: float | None = Field(
        description="% de conversas sem violação válida (1 casa); `null` sem conversa analisada."
    )
    aprovadas: int
    analisadas: int
    variacao: float | None = Field(
        description=(
            "Pontos percentuais contra o período anterior de mesmo tamanho (1 casa); "
            "`null` se faltar um dos lados."
        )
    )


class ResumoQualidadeSchema(BaseModel):
    de: date
    ate: date
    analisadas: int
    metricas: list[MetricaResumoSchema]
    custo_sem_base: bool = Field(
        description="Alguma conversa do período ficou sem base de custo (não avaliada)."
    )


class PercentuaisSchema(BaseModel):
    """% de conversas sem violação válida por métrica; `null` sem conversa analisada."""

    regras: float | None
    ferramenta: float | None
    fala_fiel: float | None
    eficiencia: float | None


class PontoDiaSchema(BaseModel):
    dia: date
    analisadas: int
    sem_analise: bool = Field(description="O dia ainda não foi analisado (sem linha de análise).")
    metricas: PercentuaisSchema


class MarcaNaoEErroSchema(BaseModel):
    por_email: str | None
    em: datetime


class ItemViolacaoSchema(BaseModel):
    id: UUID
    dia: date
    loja_id: UUID
    loja_nome: str
    metrica: Metrica
    checagem: str
    motivo: str
    nao_e_erro: MarcaNaoEErroSchema | None


class PaginaViolacoesSchema(BaseModel):
    itens: list[ItemViolacaoSchema]
    total: int
    pagina: int
    por_pagina: int


class FerramentaTrechoSchema(BaseModel):
    nome: str | None = None
    entrada: dict[str, Any] | None = None
    saida: dict[str, Any] | None = None
    erro: bool | None = None
    recusa: bool | None = None


class TrechoSchema(BaseModel):
    """Trecho anonimizado do turno (sem telefone nem nome do cliente)."""

    cliente: list[str]
    resposta_anterior: str | None
    respostas: list[str]
    ferramentas: list[FerramentaTrechoSchema]


class DetalheViolacaoSchema(ItemViolacaoSchema):
    turno_indice: int | None
    trecho: TrechoSchema | None


def _pct(valor: Decimal | None) -> float | None:
    return None if valor is None else float(valor)


def resumo_para_schema(r: ResumoQualidade) -> ResumoQualidadeSchema:
    return ResumoQualidadeSchema(
        de=r.periodo.de,
        ate=r.periodo.ate,
        analisadas=r.analisadas,
        metricas=[_metrica(m) for m in r.metricas],
        custo_sem_base=r.custo_sem_base,
    )


def _metrica(m: IndicadorMetrica) -> MetricaResumoSchema:
    return MetricaResumoSchema(
        metrica=m.metrica,
        percentual=_pct(m.percentual),
        aprovadas=m.aprovadas,
        analisadas=m.analisadas,
        variacao=_pct(m.variacao),
    )


def ponto_para_schema(p: PontoDia) -> PontoDiaSchema:
    return PontoDiaSchema(
        dia=p.dia,
        analisadas=p.analisadas,
        sem_analise=p.sem_analise,
        metricas=PercentuaisSchema(**{m.value: _pct(v) for m, v in p.percentuais.items()}),
    )


def item_para_schema(i: ItemViolacao) -> ItemViolacaoSchema:
    return ItemViolacaoSchema(**_campos_item(i))


def _campos_item(i: ItemViolacao) -> dict[str, Any]:
    return {
        "id": i.id,
        "dia": i.dia,
        "loja_id": i.loja_id,
        "loja_nome": i.loja_nome,
        "metrica": i.metrica,
        "checagem": i.checagem,
        "motivo": i.motivo,
        "nao_e_erro": (
            None
            if i.nao_e_erro is None
            else MarcaNaoEErroSchema(por_email=i.nao_e_erro.por_email, em=i.nao_e_erro.em)
        ),
    }


def pagina_para_schema(p: PaginaViolacoes, pagina: int, por_pagina: int) -> PaginaViolacoesSchema:
    return PaginaViolacoesSchema(
        itens=[item_para_schema(i) for i in p.itens],
        total=p.total,
        pagina=pagina,
        por_pagina=por_pagina,
    )


def _trecho(t: TrechoViolacao | None) -> TrechoSchema | None:
    if t is None:
        return None
    return TrechoSchema(
        cliente=list(t.cliente),
        resposta_anterior=t.resposta_anterior,
        respostas=list(t.respostas),
        ferramentas=[FerramentaTrechoSchema.model_validate(dict(f)) for f in t.ferramentas],
    )


def detalhe_para_schema(d: DetalheViolacao) -> DetalheViolacaoSchema:
    return DetalheViolacaoSchema(
        **_campos_item(d.item), turno_indice=d.turno_indice, trecho=_trecho(d.trecho)
    )
