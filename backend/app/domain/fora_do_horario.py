"""Ganho fora do horario: o que a IA fez enquanto a loja estava fechada.

Funcoes puras sobre as respostas da IA do periodo e a grade ATUAL da loja (sem historico de
horarios: a grade de hoje vale para o passado). Os instantes chegam em UTC (aware) e sao lidos em
hora local (`FUSO`, UTC-3 fixo) antes de comparar com a grade, que nao tem fuso. Feriados ficam
de fora, como no resto do relogio da loja.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.domain.metricas import FUSO
from app.domain.relogio_turno import LojaFechada, situacao_loja
from app.domain.retirada import HorarioFuncionamento


@dataclass(frozen=True, slots=True)
class RespostaIa:
    """Uma mensagem de saida da IA (`autor='ia'`) dentro do periodo."""

    conversa_id: UUID
    lead_id: UUID | None
    enviada_em: datetime
    cliente_em: datetime | None
    """Ultima mensagem do cliente antes desta resposta (None se nao houve)."""


@dataclass(frozen=True, slots=True)
class HandoffIa:
    """A IA passou o lead a um vendedor (evento `dono_mudou` com motivo)."""

    lead_id: UUID | None
    em: datetime


@dataclass(frozen=True, slots=True)
class ResumoForaDoHorario:
    conversas: int
    acordos: int
    prontos_vendedor: int
    espera_media: timedelta | None
    """Da 1a resposta fora do horario ate a proxima abertura, media por conversa."""
    tempo_resposta_medio: timedelta | None
    """Da ultima mensagem do cliente ate a 1a resposta fora do horario, media por conversa."""


def _local(instante: datetime) -> datetime:
    """Hora local da loja, sem fuso (como `HorarioFuncionamento` espera)."""
    if instante.tzinfo is None:
        instante = instante.replace(tzinfo=UTC)
    return instante.astimezone(FUSO).replace(tzinfo=None)


def fora_do_horario(horarios: HorarioFuncionamento, instante: datetime) -> bool:
    """A loja estava fechada no instante? A hora de abrir conta como aberta; a de fechar, fora.

    Grade sem nenhum dia legivel: `False` (nao da para afirmar que estava fechada).
    """
    return isinstance(situacao_loja(horarios, _local(instante)), LojaFechada)


def espera_ate_abrir(horarios: HorarioFuncionamento, instante: datetime) -> timedelta | None:
    """Tempo do instante ate a proxima abertura; `None` se aberta, sem grade ou sem proxima."""
    local = _local(instante)
    situacao = situacao_loja(horarios, local)
    if isinstance(situacao, LojaFechada) and situacao.abre_em is not None:
        return situacao.abre_em - local
    return None


def _media(valores: Sequence[timedelta]) -> timedelta | None:
    return sum(valores, timedelta()) / len(valores) if valores else None


def resumir_fora_do_horario(
    horarios: HorarioFuncionamento,
    respostas: Sequence[RespostaIa],
    leads_com_acordo: frozenset[UUID],
    handoffs: Sequence[HandoffIa],
) -> ResumoForaDoHorario:
    """Conta as conversas em que a IA respondeu com a loja fechada e o que saiu delas.

    A conversa conta se tiver ao menos uma resposta da IA fora do horario (varias na mesma
    conversa contam uma vez). Acordos e prontos para o vendedor sao leads distintos dessas
    conversas; "pronto" e o lead com passagem ao vendedor em instante fora do horario.
    """
    primeira_por_conversa: dict[UUID, RespostaIa] = {}
    for r in sorted(respostas, key=lambda r: r.enviada_em):
        if r.conversa_id not in primeira_por_conversa and fora_do_horario(horarios, r.enviada_em):
            primeira_por_conversa[r.conversa_id] = r

    primeiras = list(primeira_por_conversa.values())
    leads = {r.lead_id for r in primeiras if r.lead_id is not None}
    prontos = {
        h.lead_id for h in handoffs if h.lead_id in leads and fora_do_horario(horarios, h.em)
    }
    esperas = [e for r in primeiras if (e := espera_ate_abrir(horarios, r.enviada_em)) is not None]
    tempos = [r.enviada_em - r.cliente_em for r in primeiras if r.cliente_em is not None]
    return ResumoForaDoHorario(
        conversas=len(primeiras),
        acordos=len(leads & leads_com_acordo),
        prontos_vendedor=len(prontos),
        espera_media=_media(esperas),
        tempo_resposta_medio=_media(tempos),
    )
