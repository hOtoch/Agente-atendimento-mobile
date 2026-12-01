"""Entrada de mensagens do canal, em memoria, para os casos que passam pelo recebimento.

`/reset` e `/ia` sao interceptados no RECEBIMENTO (antes de enfileirar), nao no agente; por isso o
caso "Reset no WhatsApp" precisa do `ReceberMensagem` e nao so do `ProcessarConversa`.

`montar_entrada` liga o preprocessador `entrada/comandos.py` (#103) com acoes em memoria: o reset
chama `RepositorioConversasEval.esquecer_contato` (o lead some e a proxima mensagem do contato
nasce num lead novo) e o `/ia` limpa o handoff do estado.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import Any
from uuid import UUID, uuid4

from app.application.canal import (
    Canal,
    CanalPort,
    MensagemEntrada,
    MensagemSaida,
    ReceberMensagem,
    TipoMensagem,
)
from app.application.comandos_cliente import ExecutarComandoCliente
from app.application.entrada.comandos import criar_preprocessador
from app.application.handoff import ConflitoDono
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


class AcoesConversaEval:
    """`AcoesDaConversa` em memoria: o que o painel faria no `/reset` e no `/ia`.

    O ambiente do eval nao tem `CasosHandoff`: o handoff vive so no estado do atendimento, entao
    devolver = limpar `handoff_solicitado` e marcar `devolvida_a_ia` (como o painel); resetar =
    esquecer o contato (proxima mensagem nasce num lead novo).
    """

    def __init__(self, amb: Ambiente, repo: RepositorioConversasEval) -> None:
        self._amb = amb
        self._repo = repo

    async def resetar(self, loja_id: UUID, lead_id: UUID) -> None:
        for chave, (lead, _) in list(self._repo._por_contato.items()):
            if lead == lead_id:
                self._repo.esquecer_contato(*chave)

    async def devolver(self, loja_id: UUID, lead_id: UUID) -> None:
        estado = await self._amb.atendimento.obter(loja_id, lead_id)
        if not estado.handoff_solicitado:
            raise ConflitoDono("a conversa ja e da IA")
        await self._amb.atendimento.salvar(
            loja_id,
            lead_id,
            replace(estado, handoff_solicitado=False, motivo_handoff=None, devolvida_a_ia=True),
        )


class EventosEval:
    """`RegistroDeEventos` sobre o `EventosEmMemoria` do ambiente."""

    def __init__(self, amb: Ambiente) -> None:
        self._amb = amb

    async def registrar_evento(
        self, loja_id: UUID, lead_id: UUID, tipo: str, payload: dict[str, Any]
    ) -> None:
        await self._amb.eventos.registrar(loja_id, lead_id, tipo, payload)


def montar_entrada(
    repo: RepositorioConversasEval,
    agendar: Callable[[UUID], Awaitable[None]],
    canal: CanalPort | None = None,
) -> ReceberMensagem:
    """O `ReceberMensagem` do eval, com os comandos do cliente (`/reset`, `/ia`) da #103.

    Sem `canal`, os comandos sao interceptados mas a resposta nao vai a lugar nenhum.
    """
    amb = repo._amb

    async def ativos(_loja_id: UUID) -> bool:
        return True

    async def responder(msg: MensagemEntrada, texto: str) -> None:
        if canal is None:
            return
        await canal.enviar(
            MensagemSaida(
                loja_id=msg.loja_id,
                canal=msg.canal,
                destinatario=msg.remetente,
                tipo=TipoMensagem.TEXTO,
                texto=texto,
                midia_url=None,
            )
        )

    executar = ExecutarComandoCliente(
        leads=repo, casos=AcoesConversaEval(amb, repo), eventos=EventosEval(amb)
    )
    comandos = criar_preprocessador(ativos=ativos, executar=executar, responder=responder)
    return ReceberMensagem(repo, agendar, preprocessadores=[comandos])
