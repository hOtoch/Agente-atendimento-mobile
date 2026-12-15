"""Varredura de mensagens sem resposta (spec 031, SCRUM-173): a rede de seguranca da fila.

O cron `varredura_sem_resposta_cron` (worker, a cada minuto) pede as conversas da IA cuja ultima
mensagem do cliente esta sem resposta ha mais de `SEM_RESPOSTA_APOS` (5 min) e, para cada uma que a
IA ainda atende (loja liberada e IA ligada, a mesma `GuardaLiberacao` do turno), aplica a regra
unica de `RecuperarTurno.apos_falha` com a causa `sem_resposta`: ela grava o `turno_falhou`,
rebobina o cursor e decide. Na 1a vez a conversa e agendada de novo (a IA responde); se a mensagem
ja teve nova tentativa, vai ao vendedor com a frase fixa.

Nao reprocessa a mesma mensagem a cada minuto: o `turno_falhou` que a regra grava segura a conversa
por mais `SEM_RESPOSTA_APOS` (a consulta ignora a mensagem cujo ultimo `turno_falhou` e mais novo
que o limite), tempo de sobra para o turno agendado rodar. Se ele nao responder, a proxima varredura
depois dessa janela conta a falha seguinte e o vendedor assume.

Duas travas de seguranca:

- roda sob a trava da conversa (como o retorno da IA): turno rodando = conversa respondida pelo
  proprio turno, fica para o proximo minuto;
- so olha mensagens com menos de `IDADE_MAXIMA`: historico de quando a IA estava desligada (a
  mensagem foi consumida sem resposta) nao vira atendimento horas depois, ao liberar a loja.

Mensagem calada pelo horario da IA (evento `ia_fora_do_horario` sem `ia_retomou_horario` depois,
spec 034) tambem fica de fora (na consulta): a retomada da abertura responde a ela, sem falha.

Mensagem consumida com a IA calada por pausa, suspensao ou falta de liberacao (evento `ia_calada`
da mesma mensagem, spec 044) tambem fica de fora: ao religar, so valem as mensagens seguintes.

Conversa com o vendedor e loja com a IA desligada ou suspensa ficam de fora (o retorno da IA tem
regra propria para o vendedor calado).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final, Protocol
from uuid import UUID

from app.application.agendamento import AgendadorConversas, TravaConversa
from app.application.canal import Canal
from app.domain.resiliencia import SEM_RESPOSTA_APOS, AposFalha

log = logging.getLogger(__name__)

CAUSA_SEM_RESPOSTA: Final = "sem_resposta"
"""`causa` do evento `turno_falhou` gravado pela varredura."""

IDADE_MAXIMA: Final = timedelta(hours=2)
"""Mensagem sem resposta mais velha que isso nao e retomada (e historico, nao falha da fila)."""

LIMITE_POR_RODADA: Final = 20
"""Conversas por minuto: o que passar fica para o minuto seguinte (a mais antiga primeiro)."""

TRAVA_TTL_S: Final = 120.0


@dataclass(frozen=True, slots=True)
class CandidataSemResposta:
    loja_id: UUID
    conversa_id: UUID
    canal: Canal
    contato: str


class LeituraSemResposta(Protocol):
    async def candidatas(
        self, *, antes_de: datetime, depois_de: datetime, limite: int
    ) -> list[CandidataSemResposta]:
        """Conversas da IA cuja ultima entrada do cliente e de `depois_de` a `antes_de`, sem saida
        depois dela e sem `turno_falhou` dessa mensagem mais novo que `antes_de`. Mais antiga
        primeiro, no maximo `limite`."""
        ...


class GuardaIA(Protocol):
    async def ia_atende(self, loja_id: UUID, canal: Canal, contato: str) -> bool: ...


class RegraDeRecuperacao(Protocol):
    async def apos_falha(self, conversa_id: UUID, causa: str) -> AposFalha | None: ...


def _agora_utc() -> datetime:
    return datetime.now(UTC)


class VarrerSemResposta:
    """Uma rodada da varredura. `__call__` devolve quantas conversas tratou."""

    def __init__(
        self,
        *,
        leitura: LeituraSemResposta,
        guarda: GuardaIA,
        recuperacao: RegraDeRecuperacao,
        agendador: AgendadorConversas,
        trava: TravaConversa,
        agora: Callable[[], datetime] = _agora_utc,
        limite: int = LIMITE_POR_RODADA,
        trava_ttl_s: float = TRAVA_TTL_S,
    ) -> None:
        self._leitura = leitura
        self._guarda = guarda
        self._recuperacao = recuperacao
        self._agendador = agendador
        self._trava = trava
        self._agora = agora
        self._limite = limite
        self._trava_ttl_s = trava_ttl_s

    async def __call__(self) -> int:
        agora = self._agora()
        candidatas = await self._leitura.candidatas(
            antes_de=agora - SEM_RESPOSTA_APOS,
            depois_de=agora - IDADE_MAXIMA,
            limite=self._limite,
        )
        tratadas = 0
        for candidata in candidatas:
            try:
                if await self._tratar(candidata):
                    tratadas += 1
            except Exception:
                # uma conversa com problema nao segura as outras; o proximo minuto tenta de novo
                log.exception("varredura sem resposta falhou (conversa %s)", candidata.conversa_id)
        return tratadas

    async def _tratar(self, candidata: CandidataSemResposta) -> bool:
        if not await self._guarda.ia_atende(candidata.loja_id, candidata.canal, candidata.contato):
            return False
        conversa_id = candidata.conversa_id
        if not await self._trava.adquirir(conversa_id, self._trava_ttl_s):
            return False  # um turno esta rodando: ele mesmo responde ou falha
        try:
            decisao = await self._recuperacao.apos_falha(conversa_id, CAUSA_SEM_RESPOSTA)
            if decisao is None:
                return False  # foi respondida no meio do caminho
            if decisao is AposFalha.NOVA_TENTATIVA:
                log.warning("conversa %s sem resposta; a IA vai responder de novo", conversa_id)
                await self._agendador.agendar(conversa_id)
            else:
                log.error("conversa %s sem resposta de novo; passada ao vendedor", conversa_id)
            return True
        finally:
            await self._trava.liberar(conversa_id)
