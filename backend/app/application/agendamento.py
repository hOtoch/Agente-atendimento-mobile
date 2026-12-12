"""Buffer por conversa (debounce), trava e processamento "quando quieto".

O cliente manda varias mensagens seguidas; so processamos quando passou `janela_s` desde a
ULTIMA, e nunca dois workers na mesma conversa ao mesmo tempo. Este modulo so define portas
(`Protocol`), o caso de uso e implementacoes em memoria para testes; Redis/arq ficam em infra.

Contrato do agendador (o timestamp da ultima mensagem fica guardado nele, pois API e worker sao
processos diferentes):

- `agendar`: registra uma mensagem nova e agenda o job para agora + janela.
- `pendente`: instante da ultima mensagem ainda nao processada (ou None).
- `reagendar`: agenda o job de novo daqui a `atraso_s`. Sem `nova_tentativa`, e idempotente para a
  mesma ultima mensagem (nao duplica o job ja agendado por `agendar`); com `nova_tentativa=True`
  cria um job novo (usado quando a trava estava ocupada).
- `concluir`: marca como processado ate `ate`, a menos que tenha chegado mensagem mais nova.

Turno que falha (spec 031): com `recuperacao` (`RecuperarTurno`), o erro ou o tempo-limite do turno
nao se perde: o cursor volta para antes da mensagem sem resposta, a falha e registrada e a regra
`decidir_apos_falha` manda tentar de novo ou chamar o vendedor. Cancelamento (deploy) so rebobina e
repropaga: o arq roda o job de novo.
"""

from __future__ import annotations

import asyncio
import contextlib
import heapq
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.application.agente.transcricao import CursorEntrada
from app.application.relogio import RelogioPort
from app.domain.resiliencia import AposFalha, decidir_apos_falha

log = logging.getLogger(__name__)


class AgendadorConversas(Protocol):
    async def agendar(self, conversa_id: UUID) -> None: ...

    async def pendente(self, conversa_id: UUID) -> float | None: ...

    async def reagendar(
        self, conversa_id: UUID, atraso_s: float, *, nova_tentativa: bool = False
    ) -> None: ...

    async def concluir(self, conversa_id: UUID, ate: float) -> None: ...


class TravaConversa(Protocol):
    async def adquirir(self, conversa_id: UUID, ttl_s: float) -> bool: ...

    async def liberar(self, conversa_id: UUID) -> None: ...

    async def renovar(self, conversa_id: UUID, ttl_s: float) -> bool:
        """Estende o prazo da trava para `ttl_s` a partir de agora, so se quem chama for o dono.

        Quem nao e dono (nunca adquiriu, ou a trava venceu e outro adquiriu) recebe False e nao
        mexe em nada.
        """
        ...


CAUSA_ERRO = "erro"
CAUSA_TEMPO = "tempo"


@dataclass(frozen=True, slots=True)
class SemResposta:
    """Mensagens do cliente sem nenhuma saida depois delas."""

    mensagem_id: UUID
    """A ultima entrada do cliente: a chave da contagem de falhas."""
    primeira: CursorEntrada
    """A primeira entrada sem resposta: o cursor volta para antes dela."""


class DadosDoTurno(Protocol):
    """O que a recuperacao precisa saber e gravar sobre a conversa (SQL em producao)."""

    async def sem_resposta(self, conversa_id: UUID) -> SemResposta | None:
        """None se a conversa nao tem entrada do cliente ou ja houve saida depois da ultima."""
        ...

    async def rebobinar(self, conversa_id: UUID, primeira: CursorEntrada) -> None:
        """Volta o cursor `consumido_ate` para antes de `primeira` (so se ele estiver depois)."""
        ...

    async def registrar_falha(self, conversa_id: UUID, mensagem_id: UUID, causa: str) -> int:
        """Grava o evento `turno_falhou`; devolve quantos ha da mesma mensagem (este incluso)."""
        ...


class RecuperarTurno:
    """Regra de recuperacao da mensagem sem resposta: rebobina, conta a falha e decide.

    Usada pelo job (erro ou estouro do turno) e pela varredura de mensagens sem resposta.
    """

    def __init__(
        self,
        *,
        dados: DadosDoTurno,
        passar_ao_vendedor: Callable[[UUID], Awaitable[None]],
    ) -> None:
        self._dados = dados
        self._passar_ao_vendedor = passar_ao_vendedor

    async def apos_falha(self, conversa_id: UUID, causa: str) -> AposFalha | None:
        """None: a conversa ja esta respondida (nada a fazer). `NOVA_TENTATIVA`: quem chama
        reagenda. `VENDEDOR`: a conversa ja foi transferida (frase ao cliente e aviso da equipe)."""
        pendente = await self._dados.sem_resposta(conversa_id)
        if pendente is None:
            return None
        falhas = await self._dados.registrar_falha(conversa_id, pendente.mensagem_id, causa)
        await self._dados.rebobinar(conversa_id, pendente.primeira)
        decisao = decidir_apos_falha(falhas)
        if decisao is AposFalha.VENDEDOR:
            await self._passar_ao_vendedor(conversa_id)
        return decisao

    async def apos_cancelamento(self, conversa_id: UUID) -> None:
        """Deploy/reinicio: so rebobina, sem evento (nao e falha)."""
        pendente = await self._dados.sem_resposta(conversa_id)
        if pendente is not None:
            await self._dados.rebobinar(conversa_id, pendente.primeira)


class ProcessarQuandoQuieto:
    """Corpo do job: so processa se a janela passou desde a ultima mensagem e se ha trava."""

    def __init__(
        self,
        *,
        agendador: AgendadorConversas,
        trava: TravaConversa,
        relogio: RelogioPort,
        processar: Callable[[UUID], Awaitable[None]],
        janela_s: float = 10.0,
        trava_ttl_s: float = 300.0,
        espera_trava_s: float = 1.0,
        renovacao_trava_s: float = 60.0,
        recuperacao: RecuperarTurno | None = None,
    ) -> None:
        self._agendador = agendador
        self._trava = trava
        self._relogio = relogio
        self._processar = processar
        self._janela_s = janela_s
        self._trava_ttl_s = trava_ttl_s
        self._espera_trava_s = espera_trava_s
        self._renovacao_trava_s = renovacao_trava_s
        self._recuperacao = recuperacao

    async def _renovar_enquanto_roda(self, conversa_id: UUID) -> None:
        """Mantem a trava viva enquanto o turno roda (cancelada no fim do turno).

        Usa o tempo real do asyncio: a trava vence em tempo real no Redis.
        """
        while True:
            await asyncio.sleep(self._renovacao_trava_s)
            try:
                if not await self._trava.renovar(conversa_id, self._trava_ttl_s):
                    log.warning("trava da conversa %s perdida durante o turno", conversa_id)
                    return
            except Exception:
                log.exception("falha ao renovar a trava da conversa %s", conversa_id)

    async def __call__(self, conversa_id: UUID) -> None:
        ultima = await self._agendador.pendente(conversa_id)
        if ultima is None:
            # nada novo desde o ultimo processamento (job duplicado ou atrasado)
            return
        decorrido = self._relogio.agora() - ultima
        if decorrido < self._janela_s:
            await self._agendador.reagendar(conversa_id, self._janela_s - decorrido)
            return
        if not await self._trava.adquirir(conversa_id, self._trava_ttl_s):
            await self._agendador.reagendar(conversa_id, self._espera_trava_s, nova_tentativa=True)
            return
        renovacao = asyncio.create_task(self._renovar_enquanto_roda(conversa_id))
        erro: Exception | None = None
        try:
            await self._processar(conversa_id)
        except asyncio.CancelledError:
            await self._apos_cancelamento(conversa_id)
            raise
        except Exception as exc:
            if self._recuperacao is None:
                raise
            erro = exc
        finally:
            renovacao.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await renovacao
            await self._trava.liberar(conversa_id)
        if erro is not None:
            await self._recuperar(conversa_id, erro, ultima)
            return
        await self._agendador.concluir(conversa_id, ultima)

    async def _apos_cancelamento(self, conversa_id: UUID) -> None:
        """Cancelamento (deploy): devolve a mensagem ao cursor mesmo que cancelem de novo."""
        if self._recuperacao is None:
            return
        tarefa = asyncio.ensure_future(self._recuperacao.apos_cancelamento(conversa_id))
        try:
            await asyncio.shield(tarefa)
        except asyncio.CancelledError:
            log.warning("cancelamento repetido ao rebobinar a conversa %s", conversa_id)
        except Exception:
            log.exception("falha ao rebobinar a conversa %s apos o cancelamento", conversa_id)

    async def _recuperar(self, conversa_id: UUID, erro: Exception, ultima: float) -> None:
        """Turno que falhou ou estourou: rebobina, conta e decide (nova tentativa ou vendedor)."""
        assert self._recuperacao is not None
        causa = CAUSA_TEMPO if isinstance(erro, TimeoutError) else CAUSA_ERRO
        try:
            decisao = await self._recuperacao.apos_falha(conversa_id, causa)
        except Exception:
            log.exception("falha ao recuperar o turno da conversa %s", conversa_id)
            raise erro from None
        if decisao is AposFalha.NOVA_TENTATIVA:
            log.warning("turno da conversa %s falhou (%s); nova tentativa", conversa_id, causa)
            await self._agendador.reagendar(conversa_id, self._janela_s, nova_tentativa=True)
            return
        log.error(
            "turno da conversa %s falhou (%s)%s",
            conversa_id,
            causa,
            ": ja respondida" if decisao is None else "; conversa passada ao vendedor",
            exc_info=erro,
        )
        await self._agendador.concluir(conversa_id, ultima)


class TravaEmMemoria:
    """Trava com ttl sobre o relogio injetado (para testes)."""

    def __init__(self, relogio: RelogioPort) -> None:
        self._relogio = relogio
        self._expira_em: dict[UUID, float] = {}

    async def adquirir(self, conversa_id: UUID, ttl_s: float) -> bool:
        agora = self._relogio.agora()
        if self._expira_em.get(conversa_id, float("-inf")) > agora:
            return False
        self._expira_em[conversa_id] = agora + ttl_s
        return True

    async def liberar(self, conversa_id: UUID) -> None:
        self._expira_em.pop(conversa_id, None)

    async def renovar(self, conversa_id: UUID, ttl_s: float) -> bool:
        agora = self._relogio.agora()
        if self._expira_em.get(conversa_id, float("-inf")) <= agora:
            return False
        self._expira_em[conversa_id] = agora + ttl_s
        return True


class AgendadorEmMemoria:
    """Agendador de testes: guarda os jobs numa fila e os roda avancando o relogio falso.

    Imita o arq: o job so some depois de executar e um `job_id` repetido e ignorado.
    """

    def __init__(self, relogio: RelogioPort, *, janela_s: float = 10.0) -> None:
        self._relogio = relogio
        self._janela_s = janela_s
        self._ultima: dict[UUID, float] = {}
        self._fila: list[tuple[float, int, str, UUID]] = []
        self._ids: set[str] = set()
        self._seq = 0

    def _enfileirar(self, job_id: str, conversa_id: UUID, quando: float) -> None:
        if job_id in self._ids:
            return
        self._ids.add(job_id)
        self._seq += 1
        heapq.heappush(self._fila, (quando, self._seq, job_id, conversa_id))

    async def agendar(self, conversa_id: UUID) -> None:
        agora = self._relogio.agora()
        self._ultima[conversa_id] = agora
        self._enfileirar(f"{conversa_id}:{agora}", conversa_id, agora + self._janela_s)

    async def pendente(self, conversa_id: UUID) -> float | None:
        return self._ultima.get(conversa_id)

    async def reagendar(
        self, conversa_id: UUID, atraso_s: float, *, nova_tentativa: bool = False
    ) -> None:
        agora = self._relogio.agora()
        job_id = f"{conversa_id}:{self._ultima[conversa_id]}"
        if nova_tentativa:
            job_id += f":t{agora}"
        self._enfileirar(job_id, conversa_id, agora + atraso_s)

    async def concluir(self, conversa_id: UUID, ate: float) -> None:
        if self._ultima.get(conversa_id) == ate:
            del self._ultima[conversa_id]

    async def rodar_ate_ocioso(self, executar: Callable[[UUID], Awaitable[None]]) -> None:
        """Roda os jobs em ordem de horario ate a fila esvaziar, avancando o relogio falso."""
        while self._fila:
            quando, _, job_id, conversa_id = heapq.heappop(self._fila)
            espera = quando - self._relogio.agora()
            if espera > 0:
                await self._relogio.dormir(espera)
            try:
                await executar(conversa_id)
            finally:
                self._ids.discard(job_id)
