"""Retomada na abertura do horario da IA (spec 034, SCRUM-205).

O cron `retomada_horario_cron` (worker, a cada minuto) pede as `candidatas`: conversas da IA em que
o cliente escreveu com a IA fora do horario (o turno consumiu a mensagem, gravou o evento
`ia_fora_do_horario` e calou), ainda sem resposta, de ate `RETOMADA_MAXIMA` (72 h). A candidata
depende do EVENTO, nao do horario configurado: se a loja mudar a janela no meio do periodo
fechado, o que calou continua sendo retomado; a configuracao atual so decide se a IA atende agora
(`GuardaLiberacao.situacao_ia`).

Para cada candidata cuja situacao e `ATENDE` (no maximo `LIMITE_POR_RODADA` por rodada, a mais
antiga primeiro), sob a trava da conversa:

1. confere de novo que o dono segue sendo a IA e que ainda ha mensagem sem resposta dentro das 72 h
   (a equipe pode ter respondido no meio do caminho);
2. acrescenta a instrucao de sistema da retomada a transcricao (desculpa curta pela demora);
3. rebobina o cursor ate a primeira mensagem sem resposta, para o turno responder a ela;
4. grava o evento `ia_retomou_horario` (a conversa nao e candidata de novo);
5. agenda o turno.

Nao usa `RecuperarTurno.apos_falha`: retomar nao e falha e nao conta no limite de tentativas.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final, Protocol
from uuid import UUID

from app.application.agendamento import AgendadorConversas, DadosDoTurno, TravaConversa
from app.application.agente.conversa_portas import (
    DONO_IA,
    ConversaLead,
    RegistroEventos,
)
from app.application.canal import Canal
from app.application.llm import BlocoTexto, MensagemLLM
from app.domain.horario_ia import EVENTO_RETOMOU_HORARIO, RETOMADA_MAXIMA, SituacaoIa

log = logging.getLogger(__name__)

LIMITE_POR_RODADA: Final = 20
"""Conversas por minuto: o que passar fica para o minuto seguinte (a mais antiga primeiro)."""

TRAVA_TTL_S: Final = 120.0

INSTRUCAO_RETOMADA: Final = (
    "O cliente escreveu enquanto a loja estava fora do horario de atendimento e so agora a "
    "conversa foi retomada. Comece a resposta com uma desculpa curta pela demora, sem inventar "
    "motivo e sem se alongar, e em seguida responda normalmente o que ele pediu."
)
"""Instrucao de sistema acrescentada a transcricao antes do turno da retomada."""


@dataclass(frozen=True, slots=True)
class CandidataRetomada:
    loja_id: UUID
    lead_id: UUID
    conversa_id: UUID
    canal: Canal
    contato: str


class LeituraRetomada(Protocol):
    async def candidatas(self, *, agora: datetime, limite: int) -> list[CandidataRetomada]:
        """Conversas da IA com `ia_fora_do_horario` depois da ultima saida e sem
        `ia_retomou_horario` depois dele, ultima entrada do cliente sem saida depois e primeira
        sem resposta de ate `RETOMADA_MAXIMA` antes de `agora`. Mais antiga primeiro."""
        ...


class GuardaHorario(Protocol):
    async def situacao_ia(self, loja_id: UUID, canal: Canal, contato: str) -> SituacaoIa: ...


class LeitorConversa(Protocol):
    async def obter_conversa(self, conversa_id: UUID) -> ConversaLead | None: ...


class GravadorTranscricao(Protocol):
    async def acrescentar(self, conversa_id: UUID, mensagens: list[MensagemLLM]) -> None: ...


def _agora_utc() -> datetime:
    return datetime.now(UTC)


class RetomarAposHorario:
    """Uma rodada da retomada. `executar` devolve quantas conversas retomou."""

    def __init__(
        self,
        *,
        leitura: LeituraRetomada,
        guarda: GuardaHorario,
        dados: DadosDoTurno,
        conversas: LeitorConversa,
        transcricao: GravadorTranscricao,
        eventos: RegistroEventos,
        agendador: AgendadorConversas,
        trava: TravaConversa,
        agora: Callable[[], datetime] = _agora_utc,
        limite: int = LIMITE_POR_RODADA,
        trava_ttl_s: float = TRAVA_TTL_S,
    ) -> None:
        self._leitura = leitura
        self._guarda = guarda
        self._dados = dados
        self._conversas = conversas
        self._transcricao = transcricao
        self._eventos = eventos
        self._agendador = agendador
        self._trava = trava
        self._agora = agora
        self._limite = limite
        self._trava_ttl_s = trava_ttl_s

    async def executar(self) -> int:
        candidatas = await self._leitura.candidatas(agora=self._agora(), limite=self._limite)
        retomadas = 0
        for candidata in candidatas:
            try:
                if await self._tratar(candidata):
                    retomadas += 1
            except Exception:
                # uma conversa com problema nao segura as outras; o proximo minuto tenta de novo
                log.exception("retomada do horario falhou (conversa %s)", candidata.conversa_id)
        return retomadas

    async def _tratar(self, candidata: CandidataRetomada) -> bool:
        situacao = await self._guarda.situacao_ia(
            candidata.loja_id, candidata.canal, candidata.contato
        )
        if situacao is not SituacaoIa.ATENDE:
            return False  # ainda fechada (ou loja nao liberada): o proximo minuto olha de novo
        conversa_id = candidata.conversa_id
        if not await self._trava.adquirir(conversa_id, self._trava_ttl_s):
            return False  # um turno esta rodando: o proximo minuto olha de novo
        try:
            return await self._retomar(candidata)
        finally:
            await self._trava.liberar(conversa_id)

    async def _retomar(self, candidata: CandidataRetomada) -> bool:
        conversa_id = candidata.conversa_id
        conversa = await self._conversas.obter_conversa(conversa_id)
        if conversa is None or conversa.dono != DONO_IA:
            return False  # o vendedor assumiu depois da leitura
        pendente = await self._dados.sem_resposta(conversa_id)
        if pendente is None:
            return False  # a equipe respondeu no meio do caminho
        if self._agora() - pendente.primeira.criado_em > RETOMADA_MAXIMA:
            return False
        await self._transcricao.acrescentar(
            conversa_id, [MensagemLLM("system", [BlocoTexto(INSTRUCAO_RETOMADA)])]
        )
        await self._dados.rebobinar(conversa_id, pendente.primeira)
        await self._eventos.registrar(
            candidata.loja_id, candidata.lead_id, EVENTO_RETOMOU_HORARIO, {}
        )
        await self._agendador.agendar(conversa_id)
        return True
