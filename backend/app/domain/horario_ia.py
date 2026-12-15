"""Horario de atendimento da IA (spec 034): em que dias e horas a IA responde os clientes.

Funcoes puras: o relogio e sempre o parametro `agora` (hora local da loja, naive). `None` em
`HorarioIa.dias` e "24 horas" (padrao de toda loja); senao sao 7 dias (0 = segunda, como
`date.weekday()`), cada um com uma faixa `inicio <= hora < fim` no mesmo dia ou `None` (fechado).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from enum import StrEnum

RETOMADA_MAXIMA = timedelta(hours=72)
"""Quanto tempo uma mensagem calada pelo horario ainda e respondida na abertura."""

EVENTO_FORA_DO_HORARIO = "ia_fora_do_horario"
"""Evento do lead: o turno consumiu mensagens com a IA fora do horario (payload `avisou`)."""

EVENTO_RETOMOU_HORARIO = "ia_retomou_horario"
"""Evento do lead: a IA retomou, na abertura, a conversa calada pelo horario."""

EVENTO_IA_CALADA = "ia_calada"
"""Evento do lead: o turno consumiu mensagens com a IA calada por `NAO_LIBERADA` (pausa do dono,
suspensao, aguardando liberacao); payload `mensagem_id` da ultima entrada consumida. A varredura de
mensagens sem resposta nao as responde ao religar."""

_DIAS_DA_SEMANA = 7
_DIAS_PARA_TRAS = 8


class SituacaoIa(StrEnum):
    ATENDE = "atende"
    NAO_LIBERADA = "nao_liberada"
    FORA_DO_HORARIO = "fora_do_horario"


class HorarioIaInvalido(ValueError):
    """Horario que o dominio nao aceita (`campo` = nome no painel/API, ex. `dias[3].fim`)."""

    def __init__(self, campo: str, mensagem: str) -> None:
        super().__init__(f"{campo}: {mensagem}")
        self.campo = campo
        self.mensagem = mensagem


@dataclass(frozen=True, slots=True)
class FaixaIa:
    inicio: time
    fim: time
    """`inicio < fim`, no mesmo dia (a faixa nao passa da meia-noite); o fim e exclusivo."""


@dataclass(frozen=True, slots=True)
class HorarioIa:
    dias: tuple[FaixaIa | None, ...] | None
    """`None` = 24h. Senao 7 posicoes (0 = segunda); `None` no dia = fechado; ao menos um aberto."""

    def __post_init__(self) -> None:
        if self.dias is None:
            return
        if len(self.dias) != _DIAS_DA_SEMANA:
            raise HorarioIaInvalido("dias", "informe os 7 dias da semana")
        for i, faixa in enumerate(self.dias):
            if faixa is not None and faixa.inicio >= faixa.fim:
                raise HorarioIaInvalido(f"dias[{i}].fim", "deve ser depois do início")
        if all(faixa is None for faixa in self.dias):
            raise HorarioIaInvalido("dias", "deixe ao menos um dia aberto")

    @classmethod
    def vinte_e_quatro_horas(cls) -> HorarioIa:
        return cls(None)


def ia_no_horario(h: HorarioIa, agora: datetime) -> bool:
    """A IA atende nesta hora local? (24h: sempre.)"""
    if h.dias is None:
        return True
    faixa = h.dias[agora.weekday()]
    return faixa is not None and faixa.inicio <= agora.time() < faixa.fim


def inicio_do_fechamento(h: HorarioIa, agora: datetime) -> datetime | None:
    """Fim da ultima janela antes de `agora`: o periodo fechado atual comecou ali.

    `None` em 24h ou se a IA esta no horario. Procura ate 8 dias para tras (a grade tem 7 dias e
    ao menos um aberto, entao sempre acha).
    """
    if h.dias is None or ia_no_horario(h, agora):
        return None
    for atras in range(_DIAS_PARA_TRAS + 1):
        dia = agora.date() - timedelta(days=atras)
        faixa = h.dias[dia.weekday()]
        if faixa is None:
            continue
        fim = datetime.combine(dia, faixa.fim, tzinfo=agora.tzinfo)
        if fim <= agora:
            return fim
    return None
