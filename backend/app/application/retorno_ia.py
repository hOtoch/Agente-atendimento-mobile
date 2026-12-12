"""Retorno automatico da IA (M21, #222): o vendedor nao respondeu no prazo, a IA volta a atender.

O cron `retorno_ia_cron` (worker, a cada minuto) pede as `candidatas` (conversas com o vendedor em
que o cliente espera alem do prazo da loja) e roda `RetornarIA` para cada uma. O caso de uso roda
sob a trava da conversa, como o `Vigia`, e:

1. relê a situacao e aplica `domain.retorno_ia.decidir_retorno` (o vendedor pode ter falado, ou
   assumido, no meio do caminho);
2. respeita a `GuardaLiberacao` (loja fora do simulador: nada e enviado);
3. devolve a conversa a IA em modo automatico, com a frase de retorno montada pelo dominio;
4. avisa o vendedor sem transferir nada (`avisar_sem_transferir`, motivo `ia_retornou`);
5. grava o evento `ia_retornou` (`minutos_espera`, `dentro_do_horario`);
6. agenda a conversa, para a IA responder o que ficou pendente.

Enquanto o dono era o vendedor, as mensagens do cliente foram marcadas como consumidas (a IA ficava
em silencio). Para a IA responder a elas, o cursor da transcricao volta para antes da primeira
mensagem que ficou sem resposta.

O dominio usa hora LOCAL da loja (datetime sem fuso, UTC-3); a conversao fica aqui.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from typing import Protocol
from uuid import UUID

from app.application.agendamento import AgendadorConversas, TravaConversa
from app.application.agente.conversa_portas import RegistroEventos, RepositorioProcessamento
from app.application.agente.transcricao import CursorEntrada, RepositorioTranscricao
from app.application.config.modelos import PerfilLoja
from app.application.handoff import MOTIVO_IA_RETORNOU, ConflitoDono
from app.application.onboarding.guarda import GuardaLiberacao
from app.domain.retirada import HorarioFuncionamento
from app.domain.retorno_ia import SituacaoEspera, decidir_retorno, frase_retorno

log = logging.getLogger(__name__)

EVENTO_IA_RETORNOU = "ia_retornou"
TRAVA_TTL_S = 60.0
_FUSO_LOJA = timezone(timedelta(hours=-3))  # sem horario de verao desde 2019


class LeituraRetorno(Protocol):
    async def candidatas(self, agora: datetime) -> list[tuple[UUID, UUID]]:
        """`(loja_id, conversa_id)` das conversas com o vendedor cujo prazo de espera venceu."""
        ...

    async def situacao(self, conversa_id: UUID, agora: datetime) -> SituacaoEspera | None:
        """O que o banco sabe da espera em `agora` (mesma janela de `candidatas`); None se a
        conversa nao existe. Horarios com fuso."""
        ...


class DevolucaoAutomatica(Protocol):
    """O que o `RetornarIA` usa do `CasosHandoff`."""

    async def devolver(
        self,
        loja_id: UUID,
        lead_id: UUID,
        *,
        automatico: bool = False,
        frase_retorno: str | None = None,
    ) -> object: ...

    async def avisar_sem_transferir(self, loja_id: UUID, lead_id: UUID, motivo: str) -> object: ...


class LeitorPerfil(Protocol):
    async def obter_perfil(self, loja_id: UUID) -> PerfilLoja | None: ...


def _agora_utc() -> datetime:
    return datetime.now(UTC)


def _local(momento: datetime) -> datetime:
    """Hora de parede da loja (UTC-3), sem fuso, como o dominio espera."""
    return momento.astimezone(_FUSO_LOJA).replace(tzinfo=None)


def _dentro_do_horario(horarios: HorarioFuncionamento, agora: datetime) -> bool:
    """Sem horario cadastrado nao ha como dizer que esta fora: conta como dentro."""
    if not horarios.cadastrado:
        return True
    faixa = horarios.faixa_do_dia(agora.date())
    return faixa is not None and faixa.abre <= agora.time() < faixa.fecha


class RetornarIA:
    """Corpo do retorno de UMA conversa. Devolve False se a trava estava ocupada."""

    def __init__(
        self,
        *,
        conversas: RepositorioProcessamento,
        leitura: LeituraRetorno,
        handoff: DevolucaoAutomatica,
        transcricao: RepositorioTranscricao,
        perfis: LeitorPerfil,
        eventos: RegistroEventos,
        agendador: AgendadorConversas,
        trava: TravaConversa,
        agora: Callable[[], datetime] = _agora_utc,
        guarda: GuardaLiberacao | None = None,
        trava_ttl_s: float = TRAVA_TTL_S,
    ) -> None:
        self._conversas = conversas
        self._leitura = leitura
        self._handoff = handoff
        self._transcricao = transcricao
        self._perfis = perfis
        self._eventos = eventos
        self._agendador = agendador
        self._trava = trava
        self._agora = agora
        self._guarda = guarda
        self._trava_ttl_s = trava_ttl_s

    async def __call__(self, conversa_id: UUID) -> bool:
        if not await self._trava.adquirir(conversa_id, self._trava_ttl_s):
            return False  # uma rodada da IA esta rodando: o proximo minuto tenta de novo
        try:
            await self._retornar(conversa_id)
        finally:
            await self._trava.liberar(conversa_id)
        return True

    async def _retornar(self, conversa_id: UUID) -> None:
        conversa = await self._conversas.obter_conversa(conversa_id)
        agora = self._agora()
        situacao = await self._leitura.situacao(conversa_id, agora)
        if conversa is None or situacao is None or situacao.primeira_espera_em is None:
            return
        agora_local = _local(agora)
        espera_em = situacao.primeira_espera_em
        # SCRUM-187 liga as opcoes A e B; por ora a leitura as entrega desligadas e o horario
        # (so usado pela B) nao importa.
        local = replace(situacao, primeira_espera_em=_local(espera_em))
        if decidir_retorno(local, agora_local, HorarioFuncionamento.de_mapa({})) is None:
            return
        if self._guarda is not None and not await self._guarda.ia_atende(
            conversa.loja_id, conversa.canal, conversa.contato
        ):
            return  # loja nao liberada (fora do simulador): nenhum envio automatico
        perfil = await self._perfis.obter_perfil(conversa.loja_id)
        horarios = HorarioFuncionamento.de_mapa(perfil.horarios if perfil else {})
        anterior = await self._rebobinar_cursor(conversa_id, espera_em)
        try:
            await self._handoff.devolver(
                conversa.loja_id,
                conversa.lead_id,
                automatico=True,
                frase_retorno=frase_retorno(horarios, agora_local),
            )
        except ConflitoDono:
            await self._restaurar_cursor(conversa_id, anterior)
            return  # o vendedor devolveu (ou outro caminho) antes de nos
        try:
            await self._handoff.avisar_sem_transferir(
                conversa.loja_id, conversa.lead_id, MOTIVO_IA_RETORNOU
            )
        except Exception:
            log.exception("falha ao avisar o vendedor do retorno da IA (conversa %s)", conversa_id)
        await self._eventos.registrar(
            conversa.loja_id,
            conversa.lead_id,
            EVENTO_IA_RETORNOU,
            {
                "minutos_espera": int((agora_local - _local(espera_em)).total_seconds() // 60),
                "dentro_do_horario": _dentro_do_horario(horarios, agora_local),
            },
        )
        await self._agendador.agendar(conversa_id)

    async def _rebobinar_cursor(
        self, conversa_id: UUID, primeira_espera_em: datetime
    ) -> CursorEntrada | None:
        """Volta o cursor para antes da 1a mensagem sem resposta, para a IA responder a ela.

        Devolve o cursor que valia antes (para restaurar), ou None se nada foi mexido.
        """
        atual = await self._transcricao.consumido_ate(conversa_id)
        antes = CursorEntrada(primeira_espera_em - timedelta(microseconds=1), UUID(int=0))
        if atual is None or (atual.criado_em, atual.id) <= (antes.criado_em, antes.id):
            return None
        await self._transcricao.marcar_consumidas(conversa_id, antes)
        return atual

    async def _restaurar_cursor(self, conversa_id: UUID, anterior: CursorEntrada | None) -> None:
        if anterior is not None:
            await self._transcricao.marcar_consumidas(conversa_id, anterior)
