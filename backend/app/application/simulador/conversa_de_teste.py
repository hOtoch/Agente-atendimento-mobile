"""Regra unica da conversa de teste (spec 057).

Desde o M17 o chat publico saiu: todo lead de canal `webchat` e uma conversa do Simulador do
painel. Ela nao e cliente da loja, entao fica fora do Kanban, da lista de Conversas, da tela
Hoje, do tempo real (SSE), do aviso ao vendedor no handoff e das metricas do Desempenho.
O detalhe (`obter_lead`) nao filtra: a barra de depuracao do Simulador depende dele.

Canal novo de teste no futuro entra em `CANAIS_DE_TESTE`.
"""

from __future__ import annotations

from app.application.canal import Canal

CANAIS_DE_TESTE: frozenset[Canal] = frozenset({Canal.WEBCHAT})


def e_conversa_de_teste(canal: Canal) -> bool:
    """A conversa deste canal e do Simulador (nao e cliente real)?"""
    return canal in CANAIS_DE_TESTE
