"""Retorno da IA depois do transbordo: quando ela volta sozinha e o que diz ao cliente.

O codigo decide (`deve_retornar`) e redige a frase (`frase_retorno`); o LLM so entrega o texto.
Tudo em hora local da loja (datetimes sem fuso), como em `domain/retirada.py`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from app.domain.retirada import HorarioFuncionamento

PRAZO_PADRAO_MIN = 5
PRAZO_MIN = 2
PRAZO_MAX = 60
JANELA_MARGEM_MIN = 60
"""Espera mais velha que prazo + margem nao e retomada (deploy, cron parado, conversa antiga)."""

_FRASE_FIM = "enquanto isso eu sigo com você."
_DIAS_COM_ARTIGO = (
    "na segunda",
    "na terça",
    "na quarta",
    "na quinta",
    "na sexta",
    "no sábado",
    "no domingo",
)  # indice = date.weekday()


@dataclass(frozen=True, slots=True)
class SituacaoEspera:
    """O que o banco sabe de uma conversa que esta com o vendedor."""

    dono_vendedor: bool
    vendedor_falou_desde_transferencia: bool
    """Mensagem de autor vendedor desde a ultima devolucao a IA (inclui a fala pelo celular da
    loja que provocou a pausa, gravada antes do `dono_mudou`)."""
    primeira_espera_em: datetime | None
    """1a mensagem do cliente sem saida depois dela (desde a transferencia)."""
    prazo_min: int | None
    """None = a IA nunca volta sozinha."""


def deve_retornar(s: SituacaoEspera, agora: datetime) -> bool:
    """A IA reassume? So com dono vendedor, vendedor calado, cliente esperando e prazo vencido.

    Espera mais velha que prazo + `JANELA_MARGEM_MIN` nao volta: depois de um deploy ou de o cron
    ficar parado, a IA nao responde mensagens de horas ou dias atras.
    """
    if not s.dono_vendedor or s.vendedor_falou_desde_transferencia:
        return False
    if s.primeira_espera_em is None or s.prazo_min is None:
        return False
    espera = agora - s.primeira_espera_em
    return (
        timedelta(minutes=s.prazo_min)
        <= espera
        <= timedelta(minutes=s.prazo_min + JANELA_MARGEM_MIN)
    )


def _hora(h: time) -> str:
    return f"{h.hour}h" if h.minute == 0 else f"{h.hour}h{h.minute:02d}"


def _proxima_abertura(horarios: HorarioFuncionamento, agora: datetime) -> tuple[date, time] | None:
    hoje = agora.date()
    faixa_hoje = horarios.faixa_do_dia(hoje)
    if faixa_hoje is not None and agora.time() < faixa_hoje.abre:
        return hoje, faixa_hoje.abre
    for n in range(1, 8):
        dia = hoje + timedelta(days=n)
        faixa = horarios.faixa_do_dia(dia)
        if faixa is not None:
            return dia, faixa.abre
    return None


def frase_retorno(horarios: HorarioFuncionamento, agora: datetime) -> str:
    """O que a IA diz ao voltar: vendedor ocupado, loja abre quando, ou "assim que puder"."""
    if not horarios.cadastrado:
        return f"O vendedor te responde assim que puder; {_FRASE_FIM}"
    faixa = horarios.faixa_do_dia(agora.date())
    if faixa is not None and faixa.abre <= agora.time() < faixa.fecha:
        return f"O vendedor está ocupado agora; {_FRASE_FIM}"
    abertura = _proxima_abertura(horarios, agora)
    if abertura is None:
        return f"O vendedor te responde assim que puder; {_FRASE_FIM}"
    dia, abre = abertura
    dias = (dia - agora.date()).days
    quando = "hoje" if dias == 0 else "amanhã" if dias == 1 else _DIAS_COM_ARTIGO[dia.weekday()]
    return f"O vendedor te responde quando a loja abrir, {quando} às {_hora(abre)}; {_FRASE_FIM}"
