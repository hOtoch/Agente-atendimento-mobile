"""Retorno da IA depois do transbordo: quando ela volta sozinha e o que diz ao cliente.

O codigo decide (`decidir_retorno`) e redige a frase (`frase_retorno`); o LLM so entrega o texto.
Tudo em hora local da loja (datetimes sem fuso), como em `domain/retirada.py`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import StrEnum

from app.domain.retirada import HorarioFuncionamento

PRAZO_PADRAO_MIN = 5
PRAZO_MIN = 2
PRAZO_MAX = 60
ESPERA_MAXIMA = timedelta(hours=12)
"""Espera mais velha que isso nao e retomada (deploy, cron parado, conversa antiga)."""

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


class MotivoRetorno(StrEnum):
    """Por que a IA volta a atender (evento `ia_retornou`)."""

    ESPERA = "espera"
    """O cliente escreveu e ficou sem resposta (retorno normal ou opcao A)."""
    CALADO = "calado"
    """Opcao B: ninguem falou depois da transferencia; a IA retoma o cliente."""


@dataclass(frozen=True, slots=True)
class SituacaoEspera:
    """O que o banco sabe de uma conversa que esta com o vendedor (hora local da loja)."""

    dono_vendedor: bool
    transferido_em: datetime | None
    """Ida mais recente ao lado do vendedor; None = sem evento (desde sempre)."""
    ultima_fala_vendedor_em: datetime | None
    """Ultima mensagem de autor vendedor desde a ultima devolucao a IA (inclui a fala pelo celular
    da loja que provocou a pausa, gravada antes do `dono_mudou`)."""
    primeira_espera_em: datetime | None
    """1a mensagem do cliente depois de max(transferencia, ultima fala do vendedor) sem saida."""
    cliente_escreveu_desde_transferencia: bool
    prazo_min: int | None
    """None = a IA nunca volta sozinha (desliga tambem as opcoes A e B)."""
    apos_fala_vendedor: bool
    """Opcao A da loja."""
    cliente_calado: bool
    """Opcao B da loja."""
    prazo_calado_min: int
    """Espera da opcao B, em minutos desde a transferencia."""


def loja_aberta(horarios: HorarioFuncionamento, agora: datetime) -> bool:
    """A loja esta aberta agora? Sem horario cadastrado nao ha como dizer que fechou: aberta."""
    if not horarios.cadastrado:
        return True
    faixa = horarios.faixa_do_dia(agora.date())
    return faixa is not None and faixa.abre <= agora.time() < faixa.fecha


def decidir_retorno(
    s: SituacaoEspera, agora: datetime, horarios: HorarioFuncionamento
) -> MotivoRetorno | None:
    """A IA reassume? E por que (None = nao).

    - `ESPERA`: o cliente escreveu e esta sem resposta ha `prazo_min` ou mais (e no maximo
      `ESPERA_MAXIMA`), e o vendedor nao falou ou a loja ligou a opcao A;
    - `CALADO` (opcao B): ninguem escreveu desde a transferencia, ela tem `prazo_calado_min` ou
      mais (ate `ESPERA_MAXIMA`) e a loja esta aberta agora.

    Depois de `ESPERA_MAXIMA` nada volta: a IA nao responde mensagens de horas ou dias atras.
    """
    if not s.dono_vendedor or s.prazo_min is None:
        return None
    if s.primeira_espera_em is not None and (
        s.ultima_fala_vendedor_em is None or s.apos_fala_vendedor
    ):
        espera = agora - s.primeira_espera_em
        if timedelta(minutes=s.prazo_min) <= espera <= ESPERA_MAXIMA:
            return MotivoRetorno.ESPERA
    if (
        s.cliente_calado
        and s.ultima_fala_vendedor_em is None
        and not s.cliente_escreveu_desde_transferencia
        and s.transferido_em is not None
        and timedelta(minutes=s.prazo_calado_min) <= agora - s.transferido_em <= ESPERA_MAXIMA
        and loja_aberta(horarios, agora)
    ):
        return MotivoRetorno.CALADO
    return None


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
