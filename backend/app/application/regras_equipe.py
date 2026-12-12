"""Regras da equipe por loja (spec 033): tipo de saida e a porta do repositorio.

So contratos nesta tarefa; os casos de uso (listar para a loja, criar, editar, apagar) entram na
T2. O limite de 30 regras e dos 300 caracteres e do dominio (`domain.apontamentos`): quem cria
chama `travar_loja`, conta, confere o limite e so entao grava.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class RegraEquipe:
    id: UUID
    loja_id: UUID
    texto: str
    apontamento_id: UUID | None
    criado_por: UUID | None
    criado_em: datetime
    atualizado_em: datetime


class RepositorioRegrasEquipe(Protocol):
    async def travar_loja(self, loja_id: UUID) -> None:
        """Serializa quem cria regra na loja ate o fim da transacao (conta e grava sem corrida)."""
        ...

    async def listar(self, loja_id: UUID) -> list[RegraEquipe]:
        """Da mais antiga para a mais nova (ordem de criacao); a ordem entra assim no prompt."""
        ...

    async def contar(self, loja_id: UUID) -> int: ...

    async def criar(
        self,
        loja_id: UUID,
        texto: str,
        *,
        apontamento_id: UUID | None = None,
        criado_por: UUID | None = None,
    ) -> RegraEquipe: ...

    async def editar(self, loja_id: UUID, regra_id: UUID, texto: str) -> RegraEquipe | None:
        """`None` se nao existe ou e de outra loja."""
        ...

    async def apagar(self, loja_id: UUID, regra_id: UUID) -> bool:
        """`False` se nao existe ou e de outra loja."""
        ...
