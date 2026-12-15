"""Portas do onboarding e da liberacao do agente."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import NamedTuple, Protocol
from uuid import UUID

from app.application.config.modelos import ItemChecklist, PerfilLoja
from app.domain.onboarding import Aba, RespostasNegocio, SituacaoAgente


@dataclass(frozen=True, slots=True)
class ResumoLoja:
    loja_id: UUID
    nome: str
    email_dono: str | None
    situacao: SituacaoAgente
    enviado_em: datetime | None
    ia_pausada: bool = False


class SituacaoAtual(NamedTuple):
    """Situacao da loja lida de uma vez: o que a guarda precisa para decidir."""

    situacao: SituacaoAgente
    enviado_em: datetime | None
    pausada: bool = False
    """O dono pausou a IA em Ajustes (spec 044); independente da `situacao`."""


class RepositorioOnboarding(Protocol):
    async def obter(self, loja_id: UUID) -> tuple[RespostasNegocio, frozenset[Aba]]:
        """Respostas e abas adiadas; vazios se a loja ainda nao tem linha."""
        ...

    async def salvar_negocio(self, loja_id: UUID, r: RespostasNegocio) -> None: ...

    async def salvar_adiadas(self, loja_id: UUID, abas: frozenset[Aba]) -> None: ...


class SituacaoLojas(Protocol):
    async def obter(self, loja_id: UUID) -> SituacaoAtual | None:
        """(situacao, enviado_em, pausada); None = a loja nao existe."""
        ...

    async def definir(
        self, loja_id: UUID, situacao: SituacaoAgente, *, enviado_em: datetime | None = None
    ) -> None:
        """Grava a situacao; `enviado_em=None` nao apaga a data ja gravada nem mexe na pausa."""
        ...

    async def definir_pausa(self, loja_id: UUID, pausada: bool) -> None:
        """Liga/desliga a pausa do dono; nao mexe na situacao."""
        ...

    async def listar(self) -> list[ResumoLoja]: ...

    async def por_email(self, email: str) -> UUID | None: ...


class SessoesSimulador(Protocol):
    async def registrar(self, loja_id: UUID, sessao: str) -> None: ...

    async def e_simulador(self, loja_id: UUID, sessao: str) -> bool: ...


class ConexaoWhatsapp(Protocol):
    async def conectado(self, loja_id: UUID) -> bool | None:
        """None = nao deu para consultar (Evolution fora)."""
        ...


class ChecklistLoja(Protocol):
    """`CasosDeUsoConfig` satisfaz esta porta."""

    async def checklist(self, loja_id: UUID) -> list[ItemChecklist]: ...

    async def obter_perfil(self, loja_id: UUID) -> PerfilLoja | None:
        """O perfil da loja; o onboarding le dele a garantia (obrigatoria, spec 029)."""
        ...


class ConsultaPerfilAtendimento(Protocol):
    """Se a loja ja mandou alguma versao do perfil de atendimento (aba opcional do onboarding)."""

    async def tem_versao(self, loja_id: UUID) -> bool: ...
