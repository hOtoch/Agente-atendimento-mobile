"""Schemas Pydantic da API do perfil de atendimento (separados do dominio)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.application.agente.prompt import bloco_voz
from app.application.perfil_atendimento.casos_de_uso import EstadoPerfil
from app.domain.perfil_atendimento import (
    Diferencial,
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    SituacaoPerfil,
    TomPartida,
    UsoEmoji,
    VersaoPerfil,
    VozExtraida,
)


class RespostasAtendimentoSchema(BaseModel):
    """O questionario "Como sua loja atende". Os limites de tamanho vem do dominio (422)."""

    tom: TomPartida
    emoji: UsoEmoji
    ritmo: Ritmo
    diferenciais: list[Diferencial] = Field(default_factory=list)
    diferenciais_extras: list[str] = Field(default_factory=list)
    expressoes: list[str] = Field(default_factory=list)

    def para_dominio(self) -> RespostasAtendimento:
        return RespostasAtendimento(
            tom=self.tom,
            emoji=self.emoji,
            ritmo=self.ritmo,
            diferenciais=frozenset(self.diferenciais),
            diferenciais_extras=tuple(self.diferenciais_extras),
            expressoes=tuple(self.expressoes),
        )

    @classmethod
    def de_dominio(cls, r: RespostasAtendimento) -> RespostasAtendimentoSchema:
        return cls(
            tom=r.tom,
            emoji=r.emoji,
            ritmo=r.ritmo,
            diferenciais=sorted(r.diferenciais),
            diferenciais_extras=list(r.diferenciais_extras),
            expressoes=list(r.expressoes),
        )


class VozExtraidaSchema(BaseModel):
    """O que a leitura das conversas tirou (ja filtrado); o dono ve, a equipe confere."""

    cumprimento: str | None
    despedida: str | None
    expressoes: list[str]
    frases_exemplo: list[str]

    @classmethod
    def de_dominio(cls, v: VozExtraida) -> VozExtraidaSchema:
        return cls(
            cumprimento=v.cumprimento,
            despedida=v.despedida,
            expressoes=list(v.expressoes),
            frases_exemplo=list(v.frases_exemplo),
        )


class VersaoPerfilSchema(BaseModel):
    numero: int
    situacao: SituacaoPerfil
    respostas: RespostasAtendimentoSchema
    voz: VozExtraidaSchema | None
    motivo_recusa: str | None
    texto_prompt: str
    """O bloco "Voz da loja" desta versao, exatamente como entra no prompt da IA."""
    criado_em: datetime

    @classmethod
    def de_dominio(cls, v: VersaoPerfil) -> VersaoPerfilSchema:
        perfil = PerfilAtendimento(v.respostas, v.voz or VozExtraida())
        return cls(
            numero=v.numero,
            situacao=v.situacao,
            respostas=RespostasAtendimentoSchema.de_dominio(v.respostas),
            voz=VozExtraidaSchema.de_dominio(v.voz) if v.voz is not None else None,
            motivo_recusa=v.motivo_recusa,
            texto_prompt=bloco_voz(perfil),
            criado_em=v.criado_em,
        )


class EstadoPerfilSchema(BaseModel):
    ativo: bool
    vigente: VersaoPerfilSchema | None
    """A versao aprovada em uso (vale quando `ativo`); None = vale o padrao."""
    em_andamento: VersaoPerfilSchema | None
    """A versao mais recente ainda sem desfecho: em leitura, com falha, em revisao ou recusada."""

    @classmethod
    def de_dominio(cls, e: EstadoPerfil) -> EstadoPerfilSchema:
        return cls(
            ativo=e.ativo,
            vigente=VersaoPerfilSchema.de_dominio(e.vigente) if e.vigente else None,
            em_andamento=VersaoPerfilSchema.de_dominio(e.em_andamento) if e.em_andamento else None,
        )


class EnvioPerfilSchema(EstadoPerfilSchema):
    """Resposta do envio de uma versao: o estado e um aviso que nao bloqueia."""

    aviso: str | None = None
