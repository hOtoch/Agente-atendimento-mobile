"""Retirada na loja e entrega por motoboy: quando a loja pode atender o cliente.

Tudo em hora local da loja (datetimes sem fuso). O dominio so valida e sugere: o dia da semana
vem do calendario, o horario vem do mapa `dia -> "HH:MM-HH:MM"` do perfil da loja. Loja sem
horarios cadastrados aceita a data e deixa o horario para o vendedor confirmar.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import StrEnum

ANTECEDENCIA_MIN_PADRAO = 30
MAX_DIAS_PADRAO = 30
MAX_SUGESTOES = 3
_PASSO_MIN = 30
_DIAS = ("seg", "ter", "qua", "qui", "sex", "sab", "dom")  # indice = date.weekday()
_FAIXA = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*$")


class Periodo(StrEnum):
    MANHA = "manha"
    TARDE = "tarde"
    NOITE = "noite"


_JANELA = {
    Periodo.MANHA: (time(6, 0), time(12, 0)),
    Periodo.TARDE: (time(12, 0), time(18, 0)),
    Periodo.NOITE: (time(18, 0), time(23, 0)),
}
_ORDEM_PERIODOS = (Periodo.MANHA, Periodo.TARDE, Periodo.NOITE)


def periodo_da_hora(hora: time) -> Periodo:
    if hora < _JANELA[Periodo.TARDE][0]:
        return Periodo.MANHA
    return Periodo.TARDE if hora < _JANELA[Periodo.NOITE][0] else Periodo.NOITE


# --- horario de funcionamento ---------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FaixaHorario:
    abre: time
    fecha: time


def _sem_acento(texto: str) -> str:
    base = unicodedata.normalize("NFD", texto.strip().lower())
    return "".join(c for c in base if not unicodedata.combining(c))


def _faixa(texto: str) -> FaixaHorario | None:
    casou = _FAIXA.match(texto)
    if casou is None:
        return None
    h1, m1, h2, m2 = (int(g) for g in casou.groups())
    if h1 > 23 or h2 > 23 or m1 > 59 or m2 > 59:
        return None
    abre, fecha = time(h1, m1), time(h2, m2)
    return FaixaHorario(abre, fecha) if abre < fecha else None


@dataclass(frozen=True, slots=True)
class HorarioFuncionamento:
    faixas: tuple[FaixaHorario | None, ...]
    """Uma posicao por dia da semana (0 = segunda); None = fechado."""

    @classmethod
    def de_mapa(cls, mapa: Mapping[str, str]) -> HorarioFuncionamento:
        faixas: list[FaixaHorario | None] = [None] * 7
        for dia, texto in mapa.items():
            sigla = _sem_acento(dia)[:3]
            if sigla in _DIAS:
                faixas[_DIAS.index(sigla)] = _faixa(texto)
        return cls(tuple(faixas))

    @property
    def cadastrado(self) -> bool:
        """Ha ao menos um dia com horario legivel (senao, e como se nao houvesse cadastro)."""
        return any(f is not None for f in self.faixas)

    def faixa_do_dia(self, dia: date) -> FaixaHorario | None:
        return self.faixas[dia.weekday()]


def _minutos(hora: time) -> int:
    return hora.hour * 60 + hora.minute


def _slot(minutos: int) -> time:
    return time(minutos // 60, minutos % 60)


def _dias_do_prazo(agora: datetime, max_dias: int) -> Iterator[date]:
    return (agora.date() + timedelta(days=n) for n in range(max_dias + 1))


def _ordem_de_proximidade(alvo: date, dias: Iterator[date]) -> list[date]:
    """Do mais proximo do dia pedido ao mais longe; em empate, o depois vem antes do antes."""
    return sorted(dias, key=lambda d: (abs((d - alvo).days), 0 if d >= alvo else 1))


# --- retirada na loja -----------------------------------------------------------------------


class MotivoRetirada(StrEnum):
    PASSADO = "passado"
    MUITO_CEDO = "muito_cedo"
    LOJA_FECHADA = "loja_fechada"
    FORA_DO_HORARIO = "fora_do_horario"
    LONGE_DEMAIS = "longe_demais"


@dataclass(frozen=True, slots=True)
class RetiradaValida:
    quando: datetime
    horario_a_confirmar: bool = False
    """Loja sem horarios cadastrados: o vendedor confirma o horario."""


@dataclass(frozen=True, slots=True)
class RetiradaInvalida:
    motivo: MotivoRetirada
    sugestoes: tuple[datetime, ...] = ()
    """Ate 3 horarios validos, em ordem cronologica."""


def _motivo_retirada(
    quando: datetime,
    horarios: HorarioFuncionamento,
    agora: datetime,
    antecedencia_min: int,
    max_dias: int,
) -> MotivoRetirada | None:
    if quando < agora:
        return MotivoRetirada.PASSADO
    if quando < agora + timedelta(minutes=antecedencia_min):
        return MotivoRetirada.MUITO_CEDO
    if quando.date() > agora.date() + timedelta(days=max_dias):
        return MotivoRetirada.LONGE_DEMAIS
    if not horarios.cadastrado:
        return None
    faixa = horarios.faixa_do_dia(quando.date())
    if faixa is None:
        return MotivoRetirada.LOJA_FECHADA
    if not faixa.abre <= quando.time() < faixa.fecha:
        return MotivoRetirada.FORA_DO_HORARIO
    return None


def _sugerir_retirada(
    quando: datetime,
    horarios: HorarioFuncionamento,
    agora: datetime,
    antecedencia_min: int,
    max_dias: int,
) -> tuple[datetime, ...]:
    if not horarios.cadastrado:
        return ()
    minimo = agora + timedelta(minutes=antecedencia_min)
    alvo = (_minutos(quando.time()) // _PASSO_MIN) * _PASSO_MIN
    achadas: list[datetime] = []
    for dia in _ordem_de_proximidade(quando.date(), _dias_do_prazo(agora, max_dias)):
        faixa = horarios.faixa_do_dia(dia)
        if faixa is None:
            continue
        primeiro = -(-_minutos(faixa.abre) // _PASSO_MIN) * _PASSO_MIN
        ultimo = ((_minutos(faixa.fecha) - 1) // _PASSO_MIN) * _PASSO_MIN
        escolhido = min(max(alvo, primeiro), ultimo)
        if dia == minimo.date():
            depois_do_minimo = -(-_minutos(minimo.time()) // _PASSO_MIN) * _PASSO_MIN
            escolhido = max(escolhido, depois_do_minimo)
        if not 0 <= escolhido < 24 * 60:
            continue
        candidato = datetime.combine(dia, _slot(escolhido))
        if _motivo_retirada(candidato, horarios, agora, antecedencia_min, max_dias) is None:
            achadas.append(candidato)
        if len(achadas) == MAX_SUGESTOES:
            break
    return tuple(sorted(achadas))


def validar_retirada(
    quando: datetime,
    horarios: HorarioFuncionamento,
    agora: datetime,
    antecedencia_min: int = ANTECEDENCIA_MIN_PADRAO,
    max_dias: int = MAX_DIAS_PADRAO,
) -> RetiradaValida | RetiradaInvalida:
    """A loja atende neste dia e horario? Recusa passado, loja fechada e data longe demais."""
    motivo = _motivo_retirada(quando, horarios, agora, antecedencia_min, max_dias)
    if motivo is None:
        return RetiradaValida(quando, horario_a_confirmar=not horarios.cadastrado)
    return RetiradaInvalida(
        motivo, _sugerir_retirada(quando, horarios, agora, antecedencia_min, max_dias)
    )


# --- pergunta pronta da retirada ------------------------------------------------------------

_SENHOR = ("o senhor", "senhor", "sr", "sr.")
_SENHORA = ("a senhora", "senhora", "sra", "sra.")


def _a_quem(tratamento: str | None) -> str:
    chave = (tratamento or "").strip().lower()
    if chave in _SENHOR:
        return "o senhor"
    return "a senhora" if chave in _SENHORA else "você"


def _hora_curta(hora: time) -> str:
    """9h, 18h30."""
    return f"{hora.hour}h" if hora.minute == 0 else f"{hora.hour}h{hora.minute:02d}"


def _quando_da_pergunta(data: date, agora: datetime) -> str:
    if data == agora.date():
        return "hoje"
    if data == agora.date() + timedelta(days=1):
        return "amanhã"
    return f"no dia {data:%d/%m}"


def pergunta_da_retirada(
    data_prevista: date | None,
    agora: datetime,
    horarios: HorarioFuncionamento,
    tratamento: str | None = None,
) -> str:
    """A pergunta pronta para combinar a retirada na loja: sempre exatamente uma.

    Com a data prevista valida (nao passou, a loja tem horario, abre nesse dia e, se for hoje,
    ainda nao fechou), pergunta so o horario e cita o da loja. Senao, pergunta dia e horario.
    `tratamento` aceita "o senhor"/"senhor"/"sr." e "a senhora"/"senhora"/"sra."; outro valor
    ou None e "voce".
    """
    quem = _a_quem(tratamento)
    if data_prevista is not None and data_prevista >= agora.date() and horarios.cadastrado:
        faixa = horarios.faixa_do_dia(data_prevista)
        if faixa is not None and (data_prevista > agora.date() or agora.time() < faixa.fecha):
            return (
                f"Que horas fica melhor para {quem} retirar "
                f"{_quando_da_pergunta(data_prevista, agora)} na loja? "
                f"Ela abre das {_hora_curta(faixa.abre)} às {_hora_curta(faixa.fecha)}."
            )
    return f"Qual dia e horário fica bom para {quem} retirar na loja?"


# --- dia e periodo (entrega por motoboy; retirada sem horario exato) -------------------------


class MotivoPeriodo(StrEnum):
    SEM_MOTOBOY = "sem_motoboy"
    PASSADO = "passado"
    LONGE_DEMAIS = "longe_demais"
    LOJA_FECHADA = "loja_fechada"
    FORA_DO_HORARIO = "fora_do_horario"


@dataclass(frozen=True, slots=True)
class PeriodoValido:
    dia: date
    periodo: Periodo
    horario_a_confirmar: bool = False


@dataclass(frozen=True, slots=True)
class PeriodoInvalido:
    motivo: MotivoPeriodo
    sugestoes: tuple[tuple[date, Periodo], ...] = ()
    """Ate 3 pares (dia, periodo) validos, um por dia, em ordem cronologica."""


def _motivo_periodo(
    dia: date,
    periodo: Periodo,
    horarios: HorarioFuncionamento,
    agora: datetime,
    antecedencia_min: int,
    max_dias: int,
) -> MotivoPeriodo | None:
    if dia < agora.date():
        return MotivoPeriodo.PASSADO
    if dia > agora.date() + timedelta(days=max_dias):
        return MotivoPeriodo.LONGE_DEMAIS
    inicio, fim = _JANELA[periodo]
    if horarios.cadastrado:
        faixa = horarios.faixa_do_dia(dia)
        if faixa is None:
            return MotivoPeriodo.LOJA_FECHADA
        inicio, fim = max(inicio, faixa.abre), min(fim, faixa.fecha)
        if inicio >= fim:
            return MotivoPeriodo.FORA_DO_HORARIO
    minimo = agora + timedelta(minutes=antecedencia_min)
    if datetime.combine(dia, fim) <= minimo:
        return MotivoPeriodo.PASSADO
    return None


def _sugerir_periodo(
    dia: date,
    periodo: Periodo,
    horarios: HorarioFuncionamento,
    agora: datetime,
    antecedencia_min: int,
    max_dias: int,
) -> tuple[tuple[date, Periodo], ...]:
    if not horarios.cadastrado:
        return ()
    preferencia = sorted(
        _ORDEM_PERIODOS,
        key=lambda p: abs(_ORDEM_PERIODOS.index(p) - _ORDEM_PERIODOS.index(periodo)),
    )
    achadas: list[tuple[date, Periodo]] = []
    for d in _ordem_de_proximidade(dia, _dias_do_prazo(agora, max_dias)):
        for p in preferencia:
            if _motivo_periodo(d, p, horarios, agora, antecedencia_min, max_dias) is None:
                achadas.append((d, p))
                break
        if len(achadas) == MAX_SUGESTOES:
            break
    return tuple(sorted(achadas))


def validar_periodo(
    dia: date,
    periodo: Periodo,
    horarios: HorarioFuncionamento,
    agora: datetime,
    antecedencia_min: int = ANTECEDENCIA_MIN_PADRAO,
    max_dias: int = MAX_DIAS_PADRAO,
) -> PeriodoValido | PeriodoInvalido:
    """A loja funciona em algum momento deste periodo do dia (e ainda da tempo)?"""
    motivo = _motivo_periodo(dia, periodo, horarios, agora, antecedencia_min, max_dias)
    if motivo is None:
        return PeriodoValido(dia, periodo, horario_a_confirmar=not horarios.cadastrado)
    return PeriodoInvalido(
        motivo, _sugerir_periodo(dia, periodo, horarios, agora, antecedencia_min, max_dias)
    )


def validar_entrega(
    dia: date,
    periodo: Periodo,
    horarios: HorarioFuncionamento,
    agora: datetime,
    *,
    aceita_motoboy: bool,
    antecedencia_min: int = ANTECEDENCIA_MIN_PADRAO,
    max_dias: int = MAX_DIAS_PADRAO,
) -> PeriodoValido | PeriodoInvalido:
    """Entrega por motoboy: dia e periodo, sem horario exato; so existe se a loja entrega."""
    if not aceita_motoboy:
        return PeriodoInvalido(MotivoPeriodo.SEM_MOTOBOY)
    return validar_periodo(dia, periodo, horarios, agora, antecedencia_min, max_dias)
