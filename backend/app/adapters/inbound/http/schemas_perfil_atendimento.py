"""Schemas Pydantic da API do perfil de atendimento (separados do dominio)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.application.agente.prompt import bloco_voz
from app.application.perfil_atendimento.casos_de_uso import EstadoPerfil
from app.domain.perfil_atendimento import (
    Diferencial,
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    TomPartida,
    UsoEmoji,
    VersaoPerfil,
)
from app.domain.perfil_atendimento import SituacaoPerfil as SituacaoDominio


class SituacaoPerfil(StrEnum):
    """Situacao de uma versao do perfil, como o painel a ve (o dominio tem mais valores, de uma
    leitura de conversas que nao existe mais)."""

    EM_TESTE = "em_teste"
    EM_REVISAO = "em_revisao"
    APROVADO = "aprovado"
    RECUSADO = "recusado"
    SUBSTITUIDO = "substituido"

    @classmethod
    def de_dominio(cls, situacao: SituacaoDominio) -> SituacaoPerfil:
        # versoes lidas de conversas ja viraram `substituido` na migration 0013
        if situacao in (SituacaoDominio.EM_LEITURA, SituacaoDominio.FALHA_LEITURA):
            return cls.SUBSTITUIDO
        return cls(situacao.value)


class RespostasAtendimentoSchema(BaseModel):
    """O formulario "Como sua loja atende". Os limites de tamanho vem do dominio (422)."""

    tom: TomPartida
    emoji: UsoEmoji
    ritmo: Ritmo
    diferenciais: list[Diferencial] = Field(default_factory=list)
    diferenciais_extras: list[str] = Field(default_factory=list)
    expressoes: list[str] = Field(default_factory=list)
    cumprimentos: list[str] = Field(default_factory=list)
    despedidas: list[str] = Field(default_factory=list)
    frases: list[str] = Field(default_factory=list)
    rapport: bool = True
    """A IA acompanha o jeito do cliente (quando ele escreve diferente da loja)?"""

    def para_dominio(self) -> RespostasAtendimento:
        return RespostasAtendimento(
            tom=self.tom,
            emoji=self.emoji,
            ritmo=self.ritmo,
            diferenciais=frozenset(self.diferenciais),
            diferenciais_extras=tuple(self.diferenciais_extras),
            expressoes=tuple(self.expressoes),
            cumprimentos=tuple(self.cumprimentos),
            despedidas=tuple(self.despedidas),
            frases=tuple(self.frases),
            rapport=self.rapport,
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
            cumprimentos=list(r.cumprimentos),
            despedidas=list(r.despedidas),
            frases=list(r.frases),
            rapport=r.rapport,
        )


class VersaoPerfilSchema(BaseModel):
    numero: int
    situacao: SituacaoPerfil
    respostas: RespostasAtendimentoSchema
    motivo_recusa: str | None
    texto_prompt: str
    """O bloco "Voz da loja" desta versao, exatamente como entra no prompt da IA."""
    criado_em: datetime

    @classmethod
    def de_dominio(cls, v: VersaoPerfil) -> VersaoPerfilSchema:
        perfil = PerfilAtendimento(v.respostas)
        return cls(
            numero=v.numero,
            situacao=SituacaoPerfil.de_dominio(v.situacao),
            respostas=RespostasAtendimentoSchema.de_dominio(v.respostas),
            motivo_recusa=v.motivo_recusa,
            texto_prompt=bloco_voz(perfil),
            criado_em=v.criado_em,
        )


class EstadoPerfilSchema(BaseModel):
    ativo: bool
    vigente: VersaoPerfilSchema | None
    """A versao aprovada em uso (vale quando `ativo`); None = vale o padrao."""
    em_andamento: VersaoPerfilSchema | None
    """A versao mais recente ainda sem desfecho: em teste, em revisao pela equipe ou recusada."""

    @classmethod
    def de_dominio(cls, e: EstadoPerfil) -> EstadoPerfilSchema:
        return cls(
            ativo=e.ativo,
            vigente=VersaoPerfilSchema.de_dominio(e.vigente) if e.vigente else None,
            em_andamento=VersaoPerfilSchema.de_dominio(e.em_andamento) if e.em_andamento else None,
        )


class EnvioPerfilSchema(EstadoPerfilSchema):
    """Resposta do envio de uma versao: o estado, com a versao nova `em_teste` em `em_andamento`."""
