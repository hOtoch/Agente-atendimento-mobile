"""Schemas da API do admin para a curadoria do eval (spec 036; alimentam o OpenAPI e o TS)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.application.eval_curadoria import (
    DetalheItem,
    DetalheRodada,
    LinhaCaso,
    LinhaFumaca,
    ListaRodadas,
    MarcacaoGravada,
    ResultadoMarcacao,
    RodadaEval,
)
from app.domain.eval_curadoria import (
    AlvoMarcacao,
    Concordancia,
    DecisaoCaso,
    Falta,
    Gravidade,
    Prontidao,
    SituacaoCaso,
    SituacaoCuradoria,
    SituacaoRodada,
)

MotivoRecusa = Literal["em_andamento", "limite_diario"]


class DetalheErroEval(BaseModel):
    motivo: str
    mensagem: str | None = None


class ErroEvalSchema(BaseModel):
    """Corpo de 404, 409 e 422 desta API: `detail.motivo` e um codigo estavel para a tela."""

    detail: DetalheErroEval


class ConcordanciaSchema(BaseModel):
    concordo: int
    discordo: int
    taxa: Decimal | None = Field(description="Concordo / total, 2 casas; `null` sem marcação.")

    @classmethod
    def de_dominio(cls, c: Concordancia) -> ConcordanciaSchema:
        return cls(concordo=c.concordo, discordo=c.discordo, taxa=c.taxa)


class RodadaResumoSchema(BaseModel):
    id: UUID
    situacao: SituacaoRodada
    motivo: str | None
    disparada_por: UUID | None
    disparada_por_nome: str | None
    modelos: dict[str, str]
    total_itens: int | None = Field(description="`null` até o executor planejar a rodada.")
    itens_concluidos: int
    aprovados: int
    custo_usd: Decimal
    conta_no_limite: bool
    avisos: list[str]
    criada_em: datetime
    iniciada_em: datetime | None
    concluida_em: datetime | None

    @classmethod
    def de_dominio(cls, r: RodadaEval) -> RodadaResumoSchema:
        return cls(
            id=r.id,
            situacao=r.situacao,
            motivo=r.motivo,
            disparada_por=r.disparada_por,
            disparada_por_nome=r.disparada_por_nome,
            modelos=dict(r.modelos),
            total_itens=r.total_itens,
            itens_concluidos=r.itens_concluidos,
            aprovados=r.aprovados,
            custo_usd=r.custo_usd,
            conta_no_limite=r.conta_no_limite,
            avisos=list(r.avisos),
            criada_em=r.criada_em,
            iniciada_em=r.iniciada_em,
            concluida_em=r.concluida_em,
        )


class ListaRodadasSchema(BaseModel):
    rodadas: list[RodadaResumoSchema]
    pode_rodar: bool
    motivo: MotivoRecusa | None
    rodadas_hoje: int = Field(description="Rodadas que contam no limite do dia (Brasília).")

    @classmethod
    def de_dominio(cls, lista: ListaRodadas) -> ListaRodadasSchema:
        return cls(
            rodadas=[RodadaResumoSchema.de_dominio(r) for r in lista.rodadas],
            pode_rodar=lista.pode_rodar,
            motivo=lista.motivo,
            rodadas_hoje=lista.rodadas_hoje,
        )


class FaltaSchema(BaseModel):
    tipo: Literal["caso_pendente", "caso_sem_revisao", "concordancia_baixa", "sem_rodada"]
    casos: list[str]
    taxa: Decimal | None

    @classmethod
    def de_dominio(cls, f: Falta) -> FaltaSchema:
        return cls(tipo=f.tipo, casos=list(f.casos), taxa=f.taxa)


class ProntidaoSchema(BaseModel):
    pronto: bool
    faltas: list[FaltaSchema]

    @classmethod
    def de_dominio(cls, p: Prontidao) -> ProntidaoSchema:
        return cls(pronto=p.pronto, faltas=[FaltaSchema.de_dominio(f) for f in p.faltas])


class LinhaCasoSchema(BaseModel):
    item_id: str
    titulo: str
    gravidade: str
    situacao_eval: str
    taxa: Decimal | None
    situacao_curadoria: SituacaoCuradoria
    revisado: bool
    concordancia: ConcordanciaSchema

    @classmethod
    def de_dominio(cls, c: LinhaCaso) -> LinhaCasoSchema:
        return cls(
            item_id=c.item_id,
            titulo=c.titulo,
            gravidade=c.gravidade,
            situacao_eval=c.situacao_eval,
            taxa=c.taxa,
            situacao_curadoria=c.situacao_curadoria,
            revisado=c.revisado,
            concordancia=ConcordanciaSchema.de_dominio(c.concordancia),
        )


class LinhaFumacaSchema(BaseModel):
    item_id: str
    titulo: str
    aprovado: bool

    @classmethod
    def de_dominio(cls, f: LinhaFumaca) -> LinhaFumacaSchema:
        return cls(item_id=f.item_id, titulo=f.titulo, aprovado=f.aprovado)


class DetalheRodadaSchema(BaseModel):
    rodada: RodadaResumoSchema
    concordancia: ConcordanciaSchema
    prontidao: ProntidaoSchema | None = Field(
        description="Só na última rodada concluída ou parcial."
    )
    casos: list[LinhaCasoSchema]
    fumaca: list[LinhaFumacaSchema]

    @classmethod
    def de_dominio(cls, d: DetalheRodada) -> DetalheRodadaSchema:
        return cls(
            rodada=RodadaResumoSchema.de_dominio(d.rodada),
            concordancia=ConcordanciaSchema.de_dominio(d.concordancia),
            prontidao=None if d.prontidao is None else ProntidaoSchema.de_dominio(d.prontidao),
            casos=[LinhaCasoSchema.de_dominio(c) for c in d.casos],
            fumaca=[LinhaFumacaSchema.de_dominio(f) for f in d.fumaca],
        )


class ItemEvalSchema(BaseModel):
    item_id: str
    tipo: Literal["caso", "fumaca"]
    titulo: str
    caso_hash: str
    gravidade: str
    situacao: str
    taxa: Decimal | None
    aprovado: bool
    caso: dict[str, Any] = Field(description="O caso congelado, como o eval o gravou.")
    tentativas: list[dict[str, Any]] = Field(
        description="Tentativas com transcrição, checagens e critérios do juiz."
    )


class MarcacaoSchema(BaseModel):
    item_id: str
    tentativa: int
    alvo: AlvoMarcacao
    alvo_id: str
    concorda: bool
    comentario: str | None
    admin_id: UUID
    admin_nome: str | None
    marcada_em: datetime

    @classmethod
    def de_dominio(cls, g: MarcacaoGravada) -> MarcacaoSchema:
        m = g.marcacao
        return cls(
            item_id=m.item_id,
            tentativa=m.tentativa,
            alvo=m.alvo,
            alvo_id=m.alvo_id,
            concorda=m.concorda,
            comentario=m.comentario,
            admin_id=g.admin_id,
            admin_nome=g.admin_nome,
            marcada_em=g.marcada_em,
        )


class CriterioRubricaSchema(BaseModel):
    id: str
    descricao: str


class DecisaoCasoSchema(BaseModel):
    caso_id: str
    caso_hash: str
    situacao: SituacaoCaso
    gravidade: Gravidade
    rubrica: list[CriterioRubricaSchema] | None = Field(
        description="Rubrica reescrita pelo admin; `null` mantém a do caso."
    )
    comentario: str | None

    @classmethod
    def de_dominio(cls, d: DecisaoCaso) -> DecisaoCasoSchema:
        return cls(
            caso_id=d.caso_id,
            caso_hash=d.caso_hash,
            situacao=d.situacao,
            gravidade=d.gravidade,
            rubrica=None
            if d.rubrica is None
            else [CriterioRubricaSchema(id=c.id, descricao=c.descricao) for c in d.rubrica],
            comentario=d.comentario,
        )


class DetalheItemSchema(BaseModel):
    item: ItemEvalSchema
    marcacoes: list[MarcacaoSchema]
    decisao: DecisaoCasoSchema | None
    situacao_curadoria: SituacaoCuradoria | None = Field(
        description="`null` na fumaça (só leitura, sem decisão)."
    )

    @classmethod
    def de_dominio(cls, d: DetalheItem) -> DetalheItemSchema:
        i = d.item
        return cls(
            item=ItemEvalSchema(
                item_id=i.item_id,
                tipo=i.tipo,
                titulo=i.titulo,
                caso_hash=i.caso_hash,
                gravidade=i.gravidade,
                situacao=i.situacao,
                taxa=i.taxa,
                aprovado=i.aprovado,
                caso=i.caso,
                tentativas=i.tentativas,
            ),
            marcacoes=[MarcacaoSchema.de_dominio(m) for m in d.marcacoes],
            decisao=None if d.decisao is None else DecisaoCasoSchema.de_dominio(d.decisao),
            situacao_curadoria=d.situacao_curadoria,
        )


class MarcacaoIn(BaseModel):
    tentativa: int = Field(ge=1)
    alvo: AlvoMarcacao
    alvo_id: str = Field(min_length=1, max_length=120)
    concorda: bool
    comentario: str | None = Field(default=None, max_length=2000)


class MarcacoesIn(BaseModel):
    marcacoes: list[MarcacaoIn] = Field(min_length=1, max_length=500)


class ResultadoMarcacaoSchema(BaseModel):
    caso: ConcordanciaSchema
    rodada: ConcordanciaSchema

    @classmethod
    def de_dominio(cls, r: ResultadoMarcacao) -> ResultadoMarcacaoSchema:
        return cls(
            caso=ConcordanciaSchema.de_dominio(r.caso),
            rodada=ConcordanciaSchema.de_dominio(r.rodada),
        )


class DecisaoCasoIn(BaseModel):
    caso_hash: str = Field(max_length=80, description="Hash do caso que o admin viu.")
    situacao: SituacaoCaso
    gravidade: Gravidade
    rubrica: list[CriterioRubricaSchema] | None = Field(
        default=None, description="Rubrica nova (não vazia, ids únicos); omitida mantém a do caso."
    )
    comentario: str | None = Field(default=None, max_length=2000)
