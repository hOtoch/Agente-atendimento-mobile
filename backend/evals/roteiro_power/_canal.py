"""Entrada de mensagens do canal, em memoria, para os casos que passam pelo recebimento.

`/reset` e `/ia` sao interceptados no RECEBIMENTO (antes de enfileirar), nao no agente; por isso o
caso "Reset no WhatsApp" precisa do `ReceberMensagem` e nao so do `ProcessarConversa`.

PONTO DE LIGACAO: `montar_entrada` e o unico lugar em que a entrada e montada. Quando a #103
(comandos do cliente) entrar, e aqui que o preprocessador `entrada/comandos.py` deve ser ligado,
com o `RepositorioConversasEval.esquecer_contato` chamado pelo reset (o lead some e a proxima
mensagem do contato nasce num lead novo).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from uuid import UUID, uuid4

from app.application.canal import Canal, MensagemEntrada, ReceberMensagem
from evals.ambiente import Ambiente


class RepositorioConversasEval:
    """`RepositorioConversas` sobre o `ConversasEmMemoria` do ambiente (um contato, um lead)."""

    def __init__(self, amb: Ambiente, contato: str = "eval") -> None:
        self._amb = amb
        self._por_contato: dict[tuple[Canal, str], tuple[UUID, UUID]] = {}
        self.leads: dict[UUID, UUID] = {amb.conversa_id: amb.lead_id}
        """conversa_id -> lead_id de todas as conversas ja vistas."""
        self.registradas: list[str] = []
        """Textos que chegaram a ser registrados como mensagem do cliente."""
        for canal in Canal:
            self._por_contato[(canal, contato)] = (amb.lead_id, amb.conversa_id)

    async def obter_ou_criar(self, loja_id: UUID, canal: Canal, contato: str) -> tuple[UUID, UUID]:
        existente = self._por_contato.get((canal, contato))
        if existente is not None:
            return existente
        lead_id = uuid4()
        conversa_id = self._amb.conversas.criar_conversa(
            loja_id=loja_id, lead_id=lead_id, canal=canal, contato=contato
        )
        self._por_contato[(canal, contato)] = (lead_id, conversa_id)
        self.leads[conversa_id] = lead_id
        return lead_id, conversa_id

    async def registrar_entrada(self, conversa_id: UUID, msg: MensagemEntrada) -> bool:
        self.registradas.append(msg.texto or "")
        self._amb.conversas.adicionar_entrada(conversa_id, msg.texto)
        return True

    def esquecer_contato(self, canal: Canal, contato: str) -> None:
        self._por_contato.pop((canal, contato), None)


def montar_entrada(
    repo: RepositorioConversasEval, agendar: Callable[[UUID], Awaitable[None]]
) -> ReceberMensagem:
    """O `ReceberMensagem` do eval. Hoje sem comandos do cliente (#103 liga aqui)."""
    return ReceberMensagem(repo, agendar)
