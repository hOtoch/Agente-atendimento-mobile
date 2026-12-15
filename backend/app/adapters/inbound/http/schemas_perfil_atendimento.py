"""Schemas Pydantic da API do perfil de atendimento (separados do dominio)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.application.agente.prompt import bloco_voz
from app.application.perfil_atendimento.casos_de_uso import EstadoPerfil
from app.domain.perfil_atendimento import (
    TEXTO_ACEITE,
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
    """Situacao de uma versao do perfil: aprovada (em uso desde o envio), recusada (derrubada
    pela equipe, com motivo) ou substituida por uma mais nova."""

    APROVADO = "aprovado"
    RECUSADO = "recusado"
    SUBSTITUIDO = "substituido"

    @classmethod
    def de_dominio(cls, situacao: SituacaoDominio) -> SituacaoPerfil:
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


class NovaVersaoPerfilSchema(RespostasAtendimentoSchema):
    """O envio: o formulario mais o aceite do dono (sem ele, 422 no caminho `aceite`)."""

    aceite: bool = False
    """O dono marcou que o texto que escreveu e responsabilidade da loja (`texto_aceite`)."""


class VersaoPerfilSchema(BaseModel):
    numero: int
    situacao: SituacaoPerfil
    respostas: RespostasAtendimentoSchema
    motivo_recusa: str | None
    texto_prompt: str
    """O bloco "Voz da loja" desta versao, exatamente como entra no prompt da IA."""
    criado_em: datetime
    aprovado_em: datetime | None
    """Quando a versao passou a valer."""
    enviado_por_email: str | None
    """Login de quem enviou (None nas versoes anteriores a regra do aceite)."""
    aceite_em: datetime | None
    aceite_texto: str | None
    """O texto que o dono aceitou naquele envio (None nas versoes anteriores a regra)."""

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
            aprovado_em=v.aprovado_em,
            enviado_por_email=v.enviado_por_email,
            aceite_em=v.aceite_em,
            aceite_texto=v.aceite_texto,
        )


class EstadoPerfilSchema(BaseModel):
    ativo: bool
    vigente: VersaoPerfilSchema | None
    """A versao aprovada em uso (vale quando `ativo`); None = vale o padrao."""
    recusada: VersaoPerfilSchema | None
    """A versao derrubada pela equipe, mais nova que a vigente, com o `motivo_recusa`."""
    texto_aceite: str
    """O texto do aceite que o formulario mostra (o dono precisa marcar para enviar)."""

    @classmethod
    def de_dominio(cls, e: EstadoPerfil) -> EstadoPerfilSchema:
        return cls(
            ativo=e.ativo,
            vigente=VersaoPerfilSchema.de_dominio(e.vigente) if e.vigente else None,
            recusada=VersaoPerfilSchema.de_dominio(e.recusada) if e.recusada else None,
            texto_aceite=TEXTO_ACEITE,
        )
