"""Relogio do turno: a loja esta aberta agora? e qual a saudacao do momento?

O codigo calcula e a LLM so usa o texto pronto (regra 1 do CLAUDE.md). Tudo em hora local da
loja (datetimes sem fuso), como em `domain/retirada.py`; o horario de funcionamento vem de
`HorarioFuncionamento`. Feriados ficam de fora.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta

from app.domain.retirada import HorarioFuncionamento

INTERVALO_SAUDACAO = timedelta(hours=6)
"""Depois de mais que isso sem mensagem do cliente, a IA cumprimenta de novo."""

_DIAS_A_FRENTE = 7


@dataclass(frozen=True, slots=True)
class LojaAberta:
    fecha_as: time


@dataclass(frozen=True, slots=True)
class LojaFechada:
    abre_em: datetime | None
    """Proxima abertura; None = nenhum dia dos proximos 7 tem horario."""


SituacaoLoja = LojaAberta | LojaFechada | None
"""None = loja sem horario cadastrado: nao da para afirmar se esta aberta."""


def situacao_loja(horarios: HorarioFuncionamento, agora: datetime) -> SituacaoLoja:
    """Aberta ate a hora de fechar (a de abrir ja conta como aberta; a de fechar, nao)."""
    if not horarios.cadastrado:
        return None
    faixa = horarios.faixa_do_dia(agora.date())
    if faixa is not None and faixa.abre <= agora.time() < faixa.fecha:
        return LojaAberta(faixa.fecha)
    if faixa is not None and agora.time() < faixa.abre:
        return LojaFechada(datetime.combine(agora.date(), faixa.abre))
    for n in range(1, _DIAS_A_FRENTE + 1):
        dia = agora.date() + timedelta(days=n)
        proxima = horarios.faixa_do_dia(dia)
        if proxima is not None:
            return LojaFechada(datetime.combine(dia, proxima.abre))
    return LojaFechada(None)


def saudacao(agora: datetime) -> str:
    """Bom dia das 5h as 11h59, boa tarde das 12h as 17h59, boa noite no resto."""
    if time(5, 0) <= agora.time() < time(12, 0):
        return "bom dia"
    if time(12, 0) <= agora.time() < time(18, 0):
        return "boa tarde"
    return "boa noite"


def precisa_saudar(anterior_em: datetime | None, atual_em: datetime) -> bool:
    """Na 1a mensagem da conversa (sem anterior) ou depois de mais de 6 h sem mensagem."""
    return anterior_em is None or atual_em - anterior_em > INTERVALO_SAUDACAO
