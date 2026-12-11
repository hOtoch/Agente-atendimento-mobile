"""Portas da guarda da chave do Mercado Phone por loja (spec 025).

Os casos de uso (salvar, remover, estado) entram na T3 (#421); aqui ficam so os contratos.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.domain.credencial_erp import CredencialMercadoPhone, TipoCredencial


class CofreIndisponivel(Exception):
    """O servidor nao tem chave mestra (ou ela nao presta): nada e cifrado nem decifrado."""


class CredencialIlegivel(Exception):
    """A chave guardada nao abre: a chave mestra mudou ou o dado esta corrompido."""


class CofreSegredos(Protocol):
    def cifrar(self, texto: str) -> bytes: ...

    def decifrar(self, dado: bytes) -> str:
        """`CredencialIlegivel` se o dado nao abre."""
        ...


@dataclass(frozen=True, slots=True)
class EstadoCredencial:
    configurada: bool
    tipo: TipoCredencial | None
    atualizada_em: datetime | None


class RepositorioCredencialErp(Protocol):
    """So `flush`; quem comita e o chamador."""

    async def obter(self, loja_id: UUID) -> CredencialMercadoPhone | None:
        """Decifra. `CofreIndisponivel` / `CredencialIlegivel` se nao for possivel."""
        ...

    async def estado(self, loja_id: UUID) -> EstadoCredencial:
        """Sem decifrar: funciona mesmo sem chave mestra."""
        ...

    async def salvar(self, loja_id: UUID, credencial: CredencialMercadoPhone) -> None: ...

    async def remover(self, loja_id: UUID) -> None:
        """Idempotente."""
        ...
