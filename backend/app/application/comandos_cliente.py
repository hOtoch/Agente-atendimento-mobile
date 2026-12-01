"""Caso de uso `ExecutarComandoCliente`: `/reset` e `/ia` digitados pelo cliente no canal.

Reaproveita os casos do painel (`resetar` e `devolver`); os adaptadores de canal so chamam.
Cada comando grava o evento `comando_cliente` (no `/reset`, ANTES de apagar: o evento sobrevive
desvinculado do lead) e devolve o texto que o canal envia ao cliente.
"""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID

from app.application.canal import Canal, MensagemEntrada
from app.application.handoff import ConflitoDono
from app.domain.comandos import ComandoCliente

EVENTO_COMANDO_CLIENTE = "comando_cliente"

RESPOSTA_RESET = "Conversa reiniciada. Como posso te ajudar?"
RESPOSTA_IA = "Pronto, voltei a te atender por aqui. Pode continuar de onde paramos."
RESPOSTA_IA_JA_ATENDENDO = "Já estou te atendendo por aqui. Pode continuar."
RESPOSTA_FALHA = "Não consegui fazer isso agora. Tenta de novo em instantes."


class ResolverLead(Protocol):
    async def obter_ou_criar(self, loja_id: UUID, canal: Canal, contato: str) -> tuple[UUID, UUID]:
        """`(lead_id, conversa_id)` do contato (`RepositorioConversas` satisfaz)."""
        ...


class AcoesDaConversa(Protocol):
    """O que o painel ja sabe fazer com uma conversa (`CasosPainel` satisfaz)."""

    async def resetar(self, loja_id: UUID, lead_id: UUID) -> None: ...

    async def devolver(self, loja_id: UUID, lead_id: UUID) -> Any: ...


class RegistroDeEventos(Protocol):
    async def registrar_evento(
        self, loja_id: UUID, lead_id: UUID, tipo: str, payload: dict[str, Any]
    ) -> None: ...


class ExecutarComandoCliente:
    def __init__(
        self, *, leads: ResolverLead, casos: AcoesDaConversa, eventos: RegistroDeEventos
    ) -> None:
        self._leads = leads
        self._casos = casos
        self._eventos = eventos

    async def __call__(self, msg: MensagemEntrada, comando: ComandoCliente) -> str:
        lead_id, _ = await self._leads.obter_ou_criar(msg.loja_id, msg.canal, msg.remetente)
        await self._eventos.registrar_evento(
            msg.loja_id,
            lead_id,
            EVENTO_COMANDO_CLIENTE,
            {"comando": comando.value, "canal": msg.canal.value},
        )
        if comando is ComandoCliente.RESET:
            await self._casos.resetar(msg.loja_id, lead_id)
            return RESPOSTA_RESET
        try:
            await self._casos.devolver(msg.loja_id, lead_id)
        except ConflitoDono:
            return RESPOSTA_IA_JA_ATENDENDO
        return RESPOSTA_IA
