"""Apontamentos de erro da IA (spec 033): tipos de saida e a porta do repositorio.

So contratos nesta tarefa; os casos de uso (apontar, editar, retirar, listar, fila e decisao)
entram na T2. Quem comita e o chamador: o repositorio so faz `flush`/`execute`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.domain.apontamentos import OrigemApontamento, SituacaoApontamento

POR_PAGINA_PADRAO = 20


@dataclass(frozen=True, slots=True)
class NovoApontamento:
    loja_id: UUID
    conversa_id: UUID | None
    mensagem_id: UUID | None
    usuario_id: UUID | None
    origem: OrigemApontamento
    texto_original: str
    correcao: str
    motivo: str | None = None


@dataclass(frozen=True, slots=True)
class Apontamento:
    id: UUID
    loja_id: UUID
    conversa_id: UUID | None
    mensagem_id: UUID | None
    usuario_id: UUID | None
    origem: OrigemApontamento
    texto_original: str
    correcao: str
    motivo: str | None
    situacao: SituacaoApontamento
    nota_equipe: str | None
    decidido_por: UUID | None
    decidido_em: datetime | None
    criado_em: datetime
    atualizado_em: datetime


@dataclass(frozen=True, slots=True)
class ApontamentoDaFila:
    """Linha da fila do admin: o apontamento mais o que falta para anonimizar e identificar.

    `nomes_lead` sao os nomes do cliente da conversa (vazio se a conversa sumiu); o caso de uso
    passa isso a `domain.anonimizar.anonimizar` antes de mostrar o texto, a correcao e o motivo.
    """

    apontamento: Apontamento
    loja_nome: str
    nomes_lead: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class PaginaApontamentos:
    itens: list[Apontamento]
    total: int


@dataclass(frozen=True, slots=True)
class PaginaFila:
    itens: list[ApontamentoDaFila]
    total: int


class RepositorioApontamentos(Protocol):
    async def criar(self, novo: NovoApontamento) -> Apontamento:
        """Grava pendente, com `criado_em` e `atualizado_em`."""
        ...

    async def obter(self, loja_id: UUID, apontamento_id: UUID) -> Apontamento | None:
        """`None` se nao existe ou e de outra loja."""
        ...

    async def atualizar_se_pendente(
        self, loja_id: UUID, apontamento_id: UUID, correcao: str, motivo: str | None
    ) -> bool:
        """Troca correcao e motivo so se ainda estiver pendente (condicional no banco)."""
        ...

    async def apagar_se_pendente(self, loja_id: UUID, apontamento_id: UUID) -> bool:
        """Retira o apontamento so se ainda estiver pendente (condicional no banco)."""
        ...

    async def decidir_se_pendente(
        self,
        apontamento_id: UUID,
        situacao: SituacaoApontamento,
        nota: str | None,
        decidido_por: UUID | None,
        decidido_em: datetime,
    ) -> bool:
        """Grava a decisao so se ainda estiver pendente (duas decisoes juntas: so uma vale)."""
        ...

    async def listar_da_loja(
        self,
        loja_id: UUID,
        *,
        situacao: SituacaoApontamento | None = None,
        conversa_id: UUID | None = None,
        pagina: int = 1,
        por_pagina: int = POR_PAGINA_PADRAO,
    ) -> PaginaApontamentos:
        """Do mais recente para o mais antigo; `total` ignora a paginacao."""
        ...

    async def listar_fila(
        self,
        *,
        loja_id: UUID | None = None,
        situacao: SituacaoApontamento | None = None,
        pagina: int = 1,
        por_pagina: int = POR_PAGINA_PADRAO,
    ) -> PaginaFila:
        """Fila geral da equipe, do mais antigo para o mais recente (quem espera ha mais tempo)."""
        ...

    async def contar_pendentes(self) -> int:
        """Pendentes de todas as lojas (o contador do menu do admin)."""
        ...
