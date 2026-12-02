"""Ganchos da entrada: o que roda no `ReceberMensagem` antes e depois de registrar.

Ordem: `comandos` (#103) -> `mascarar` (#99) -> registra -> `vigia` (#98). Cada modulo comeca no-op
e e preenchido pela issue dona.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol
from uuid import UUID

if TYPE_CHECKING:  # `canal` importa este pacote: so tipos, sem ciclo em tempo de execucao
    from app.application.canal import MensagemEntrada


@dataclass(frozen=True, slots=True)
class Interceptada:
    """Comando do cliente: nao registra a mensagem e nao agenda o agente."""

    resposta: str | None


class PreprocessadorEntrada(Protocol):
    async def __call__(self, msg: MensagemEntrada) -> MensagemEntrada | Interceptada: ...


class AposRegistrar(Protocol):
    async def __call__(self, conversa_id: UUID, msg: MensagemEntrada) -> None: ...


__all__ = ["AposRegistrar", "Interceptada", "PreprocessadorEntrada"]
