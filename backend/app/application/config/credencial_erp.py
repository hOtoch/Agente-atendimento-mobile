"""Guarda da chave do Mercado Phone por loja (spec 025): portas e casos de uso.

A chave so entra (`salvar`); nenhuma operacao a devolve. O estado diz apenas se ha chave, de que
tipo e quando foi gravada.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.application.config.modelos import LojaNaoEncontrada
from app.application.config.portas import RepositorioLojas
from app.domain.credencial_erp import (
    CredencialMercadoPhone,
    TipoCredencial,
    interpretar_credencial,
)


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


class GerenciarCredencialErp:
    """Salvar, remover e consultar a chave da loja. Quem comita e o chamador."""

    def __init__(self, lojas: RepositorioLojas, repo: RepositorioCredencialErp) -> None:
        self._lojas = lojas
        self._repo = repo

    async def estado(self, loja_id: UUID) -> EstadoCredencial:
        await self._loja(loja_id)
        return await self._repo.estado(loja_id)

    async def salvar(self, loja_id: UUID, texto: str) -> EstadoCredencial:
        """`CredencialInvalida` se o texto nao for link/token/chave; `CofreIndisponivel` se o
        servidor nao tem chave mestra. Nos dois casos nada e gravado."""
        await self._loja(loja_id)
        credencial = interpretar_credencial(texto)
        await self._repo.salvar(loja_id, credencial)
        return await self._repo.estado(loja_id)

    async def remover(self, loja_id: UUID) -> None:
        await self._loja(loja_id)
        await self._repo.remover(loja_id)

    async def _loja(self, loja_id: UUID) -> None:
        if not await self._lojas.existe(loja_id):
            raise LojaNaoEncontrada(loja_id)
