"""Canais de mensagem: portas e caso de uso de recebimento.

A entrada so persiste e agenda; quem responde e um worker em outro processo, e a saida
volta ao cliente pelo `BarramentoMensagens` (Redis pub/sub em producao).
"""

import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol, runtime_checkable
from uuid import UUID

from app.application.entrada import AposRegistrar, Interceptada, PreprocessadorEntrada
from app.application.painel.eventos import EventoMensagemNova
from app.application.painel.publicador import (
    PublicadorPainel,
    PublicadorPainelNulo,
    publicar_sem_falhar,
)

log = logging.getLogger(__name__)


class Canal(StrEnum):
    WEBCHAT = "webchat"
    WHATSAPP = "whatsapp"
    INSTAGRAM = "instagram"


class TipoMensagem(StrEnum):
    """Valores batem com o CHECK de `mensagens.tipo`."""

    TEXTO = "texto"
    AUDIO = "audio"
    IMAGEM = "imagem"


@dataclass(frozen=True, slots=True)
class MensagemEntrada:
    loja_id: UUID
    canal: Canal
    id_externo: str
    remetente: str
    """Id do contato no canal (no webchat, o id da sessao)."""
    tipo: TipoMensagem
    texto: str | None
    midia_url: str | None
    recebida_em: datetime


@dataclass(frozen=True, slots=True)
class MensagemSaida:
    loja_id: UUID
    canal: Canal
    destinatario: str
    tipo: TipoMensagem
    texto: str | None
    midia_url: str | None


class CanalPort(Protocol):
    async def enviar(self, msg: MensagemSaida) -> None: ...


@runtime_checkable
class CanalComDigitando(Protocol):
    """Canal que mostra o "digitando..." ao cliente (WhatsApp). Os demais canais o tem sem efeito.

    Entre as partes de uma resposta longa o orquestrador chama `digitando` e espera uma pausa:
    quem nao tem o indicador (porta so com `enviar`) segue so com a pausa.
    """

    async def digitando(self, loja_id: UUID, destinatario: str, segundos: float) -> None: ...


class BarramentoMensagens(Protocol):
    async def publicar(self, topico: str, payload: dict[str, object]) -> None: ...

    def assinar(self, topico: str) -> AsyncIterator[dict[str, object]]: ...


class RepositorioConversas(Protocol):
    async def obter_ou_criar(self, loja_id: UUID, canal: Canal, contato: str) -> tuple[UUID, UUID]:
        """Devolve `(lead_id, conversa_id)`, criando o que faltar."""
        ...

    async def registrar_entrada(self, conversa_id: UUID, msg: MensagemEntrada) -> bool:
        """Idempotente por (canal, id_externo): False se a mensagem ja existia."""
        ...


class ReceberMensagem:
    """Registra a mensagem do cliente e agenda o agente.

    Ganchos (tech-spec 001): os `preprocessadores` rodam em ordem ANTES de registrar (uma
    `Interceptada` encerra tudo: nao registra, nao agenda, nao publica; a `resposta`, se houver, sai
    por `responder_interceptada`); os `apos_registrar` rodam em ordem DEPOIS de registrar uma
    mensagem nova. Falha num gancho vira log: nunca se perde a mensagem do cliente.
    """

    def __init__(
        self,
        repo: RepositorioConversas,
        agendar: Callable[[UUID], Awaitable[None]],
        painel: PublicadorPainel | None = None,
        *,
        preprocessadores: Sequence[PreprocessadorEntrada] = (),
        apos_registrar: Sequence[AposRegistrar] = (),
        responder_interceptada: Callable[[MensagemEntrada, str], Awaitable[None]] | None = None,
    ) -> None:
        self._repo = repo
        self._agendar = agendar
        self._painel = painel or PublicadorPainelNulo()
        self._preprocessadores = tuple(preprocessadores)
        self._apos_registrar = tuple(apos_registrar)
        self._responder_interceptada = responder_interceptada

    async def __call__(self, msg: MensagemEntrada) -> tuple[UUID, bool]:
        lead_id, conversa_id = await self._repo.obter_ou_criar(
            msg.loja_id, msg.canal, msg.remetente
        )
        tratada = await self._preprocessar(msg)
        if isinstance(tratada, Interceptada):
            await self._responder(msg, tratada)
            return conversa_id, False
        msg = tratada
        nova = await self._repo.registrar_entrada(conversa_id, msg)
        if nova:
            await self._agendar(conversa_id)
            await publicar_sem_falhar(
                self._painel,
                msg.loja_id,
                EventoMensagemNova(
                    lead_id=lead_id,
                    conversa_id=conversa_id,
                    autor="cliente",
                    direcao="entrada",
                    tipo=msg.tipo.value,
                    texto=msg.texto,
                    midia_url=msg.midia_url,
                    em=msg.recebida_em,
                ),
            )
            for gancho in self._apos_registrar:
                try:
                    await gancho(conversa_id, msg)
                except Exception:
                    log.exception("gancho apos registrar falhou (conversa %s)", conversa_id)
        return conversa_id, nova

    async def _preprocessar(self, msg: MensagemEntrada) -> MensagemEntrada | Interceptada:
        for gancho in self._preprocessadores:
            try:
                resultado = await gancho(msg)
            except Exception:
                log.exception("preprocessador da entrada falhou; segue com a mensagem como veio")
                continue
            if isinstance(resultado, Interceptada):
                return resultado
            msg = resultado
        return msg

    async def _responder(self, msg: MensagemEntrada, interceptada: Interceptada) -> None:
        if interceptada.resposta is None or self._responder_interceptada is None:
            return
        try:
            await self._responder_interceptada(msg, interceptada.resposta)
        except Exception:
            log.exception("falha ao responder o comando do cliente")
