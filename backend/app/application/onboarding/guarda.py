"""Trava unica do envio automatico: a IA so responde com a loja liberada (ou no simulador)."""

from __future__ import annotations

from uuid import UUID

from app.application.canal import Canal
from app.application.onboarding.portas import SessoesSimulador, SituacaoLojas
from app.domain.onboarding import SituacaoAgente, ia_pode_responder


class GuardaLiberacao:
    def __init__(self, situacoes: SituacaoLojas, simulador: SessoesSimulador) -> None:
        self.situacoes = situacoes
        self.simulador = simulador

    async def ia_atende(self, loja_id: UUID, canal: Canal, contato: str) -> bool:
        """Turno da IA, vigia e comandos. Loja inexistente conta como nao liberada."""
        atual = await self.situacoes.obter(loja_id)
        if atual is None:
            return False
        situacao = atual[0]
        if situacao is SituacaoAgente.LIBERADO:
            return True
        e_simulador = canal is Canal.WEBCHAT and await self.simulador.e_simulador(loja_id, contato)
        return ia_pode_responder(situacao, e_simulador=e_simulador)

    async def loja_liberada(self, loja_id: UUID) -> bool:
        """Follow-up: ignora o simulador."""
        atual = await self.situacoes.obter(loja_id)
        return atual is not None and ia_pode_responder(atual[0], e_simulador=False)
