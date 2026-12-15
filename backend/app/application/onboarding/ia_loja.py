"""Pausa da IA pelo dono da loja (spec 044): ler o estado e ligar/desligar.

A pausa fica separada da situacao do agente: a equipe libera e suspende sem apagar a escolha do
dono. A IA so atende com a loja liberada e sem a pausa (`GuardaLiberacao`).
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.application.config.modelos import LojaNaoEncontrada
from app.application.onboarding.portas import SituacaoLojas
from app.domain.onboarding import SituacaoAgente


@dataclass(frozen=True, slots=True)
class EstadoIa:
    situacao: SituacaoAgente
    pausada: bool

    @property
    def ligada(self) -> bool:
        """A IA atende de fato: liberada pela equipe e nao pausada pelo dono."""
        return self.situacao is SituacaoAgente.LIBERADO and not self.pausada


class CasosIaLoja:
    def __init__(self, situacoes: SituacaoLojas) -> None:
        self.situacoes = situacoes

    async def ler(self, loja_id: UUID) -> EstadoIa:
        atual = await self.situacoes.obter(loja_id)
        if atual is None:
            raise LojaNaoEncontrada(loja_id)
        return EstadoIa(atual.situacao, atual.pausada)

    async def definir_pausa(self, loja_id: UUID, *, pausada: bool) -> EstadoIa:
        """Grava a pausa em qualquer situacao (ela vale quando a loja estiver liberada)."""
        await self.ler(loja_id)  # 404 se a loja nao existe
        await self.situacoes.definir_pausa(loja_id, pausada)
        return await self.ler(loja_id)
