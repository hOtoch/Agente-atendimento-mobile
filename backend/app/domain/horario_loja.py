"""Horario de funcionamento da loja em grade (spec 053).

Antes era um texto livre (`perfil_loja.horarios`, dia -> texto) que o codigo nao lia. Agora e uma
grade de 7 dias gravada no formato canonico `{"seg": "09:00-18:00", ...}` (dia fechado omitido),
que `HorarioFuncionamento.de_mapa` (retirada) ja entende, mais uma observacao ("Feriados: fechado").

Funcoes puras, sem IO. `converter_texto_livre` e conservadora: so converte o que entende por
inteiro; qualquer entrada duvidosa devolve `None` e o texto antigo fica intacto.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import time

from app.domain.retirada import FaixaHorario

_DIAS = ("seg", "ter", "qua", "qui", "sex", "sab", "dom")  # indice = date.weekday()
_NOMES = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
_DIAS_DA_SEMANA = 7
_MAX_OBSERVACAO = 200

_CANONICO = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*$")


class HorarioLojaInvalido(ValueError):
    """Grade que o dominio nao aceita (`campo` = nome na API/painel, ex. `dias[3].fim`)."""

    def __init__(self, campo: str, mensagem: str) -> None:
        super().__init__(f"{campo}: {mensagem}")
        self.campo = campo
        self.mensagem = mensagem


@dataclass(frozen=True, slots=True)
class GradeLoja:
    dias: tuple[FaixaHorario | None, ...]
    """7 posicoes (0 = segunda); `None` = fechado; ao menos um dia aberto."""
    observacao: str = ""
    """Texto curto (ate 200 caracteres) que acompanha a grade, ex. `Feriados: fechado`."""

    def __post_init__(self) -> None:
        if len(self.dias) != _DIAS_DA_SEMANA:
            raise HorarioLojaInvalido("dias", "informe os 7 dias da semana")
        for i, faixa in enumerate(self.dias):
            if faixa is not None and faixa.abre >= faixa.fecha:
                raise HorarioLojaInvalido(f"dias[{i}].fim", "deve ser depois do início")
        if all(faixa is None for faixa in self.dias):
            raise HorarioLojaInvalido("dias", "deixe ao menos um dia aberto")
        if len(self.observacao.strip()) > _MAX_OBSERVACAO:
            raise HorarioLojaInvalido("observacao", f"use no máximo {_MAX_OBSERVACAO} caracteres")

    def para_mapa(self) -> dict[str, str]:
        """O formato canonico gravado em `perfil_loja.horarios` (dia fechado fica de fora)."""
        return {
            sigla: _hhmm(faixa)
            for sigla, faixa in zip(_DIAS, self.dias, strict=True)
            if faixa is not None
        }

    @classmethod
    def de_mapa(cls, mapa: Mapping[str, str], observacao: str = "") -> GradeLoja | None:
        """A grade do mapa canonico; `None` se vazio ou se qualquer chave/valor fugir do padrao."""
        if not mapa:
            return None
        faixas: list[FaixaHorario | None] = [None] * _DIAS_DA_SEMANA
        for chave, valor in mapa.items():
            if chave not in _DIAS:
                return None
            casou = _CANONICO.match(valor)
            if casou is None:
                return None
            faixa = _faixa(*(int(g) for g in casou.groups()))
            if faixa is None:
                return None
            faixas[_DIAS.index(chave)] = faixa
        try:
            return cls(tuple(faixas), observacao)
        except HorarioLojaInvalido:
            return None


def _hhmm(faixa: FaixaHorario) -> str:
    return f"{faixa.abre:%H:%M}-{faixa.fecha:%H:%M}"


def _faixa(h1: int, m1: int, h2: int, m2: int) -> FaixaHorario | None:
    if h1 > 23 or h2 > 23 or m1 > 59 or m2 > 59:
        return None
    abre, fecha = time(h1, m1), time(h2, m2)
    return FaixaHorario(abre, fecha) if abre < fecha else None


# --- conversao do texto livre -----------------------------------------------------------------

_DIA_TOKEN = (
    r"(?:segunda|terca|quarta|quinta|sexta|sabado|domingo|seg|ter|qua|qui|sex|sab|dom)"
    r"(?:-feira)?"
)
_RE_DIA = re.compile(rf"^({_DIA_TOKEN})$")
_RE_INTERVALO = re.compile(rf"^({_DIA_TOKEN})(?:\s+(?:a|ate|ao)\s+|\s*-\s*)({_DIA_TOKEN})$")
_RE_TODOS = re.compile(r"^(todos os dias|todo dia|diariamente)$")
_RE_FERIADO = re.compile(r"^feriados?$")
_RE_SEPARADOR = re.compile(r"\s+e\s+|\s*,\s*")
_RE_FECHADO = re.compile(r"^(fechad[oa]|nao abre|sem atendimento|folga)$")
_HORA = r"(\d{1,2})(?:h(\d{2})?|:(\d{2}))"
_RE_FAIXA_LIVRE = re.compile(rf"^(?:das\s+)?{_HORA}\s*(?:as|a|ate|-|–|—)\s*{_HORA}$")


def _normalizar(texto: str) -> str:
    base = unicodedata.normalize("NFD", texto.strip().lower())
    sem_acento = "".join(c for c in base if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acento).strip(" .;")


def _indice(token: str) -> int:
    return _DIAS.index(token[:3])


def _dias_da_chave(chave: str) -> tuple[set[int], bool] | None:
    """`(dias, cita_feriado)` da chave, ou `None` se alguma parte nao for entendida."""
    n = _normalizar(chave)
    if _RE_TODOS.match(n):
        return set(range(_DIAS_DA_SEMANA)), False
    dias: set[int] = set()
    feriado = False
    for parte in _RE_SEPARADOR.split(n):
        if _RE_FERIADO.match(parte):
            feriado = True
        elif m := _RE_INTERVALO.match(parte):
            ini, fim = _indice(m.group(1)), _indice(m.group(2))
            if ini > fim:
                return None
            dias.update(range(ini, fim + 1))
        elif m := _RE_DIA.match(parte):
            dias.add(_indice(m.group(1)))
        else:
            return None
    return dias, feriado


def _horas_da_faixa(texto: str) -> tuple[int, int, int, int] | None:
    casou = _RE_FAIXA_LIVRE.match(_normalizar(texto))
    if casou is None:
        return None
    h1, ma1, mb1, h2, ma2, mb2 = casou.groups()
    return int(h1), int(ma1 or mb1 or 0), int(h2), int(ma2 or mb2 or 0)


def _hora_legivel(hora: time) -> str:
    return f"{hora.hour}h" if hora.minute == 0 else f"{hora.hour}h{hora.minute:02d}"


def _horas(faixa: FaixaHorario) -> str:
    return f"{_hora_legivel(faixa.abre)} às {_hora_legivel(faixa.fecha)}"


def _faixa_legivel(faixa: FaixaHorario) -> str:
    return f"das {_horas(faixa)}"


def converter_texto_livre(mapa: Mapping[str, str]) -> GradeLoja | None:
    """A grade equivalente ao texto livre antigo, ou `None` se algo nao for entendido.

    Entende chaves como `Segunda a sexta`, `Seg a Sex`, `seg-sex`, `Sábado`, `Domingo e feriados`,
    `Todos os dias`, e valores como `9h às 19h`, `9h-18h`, `09:00 - 18:00`, `9:30 às 18h`,
    `Fechado`. Dia nao citado fica fechado; dia citado duas vezes e ambiguo (`None`). Feriado vira
    a observacao (`Feriados: fechado` ou `Feriados: 9h às 13h`).
    """
    if not mapa:
        return None
    canonica = GradeLoja.de_mapa(mapa)
    if canonica is not None:
        return canonica
    faixas: list[FaixaHorario | None] = [None] * _DIAS_DA_SEMANA
    citados: set[int] = set()
    observacao = ""
    for chave, valor in mapa.items():
        achado = _dias_da_chave(chave)
        if achado is None:
            return None
        dias, feriado = achado
        if _RE_FECHADO.match(_normalizar(valor)):
            faixa: FaixaHorario | None = None
        else:
            horas = _horas_da_faixa(valor)
            faixa = None if horas is None else _faixa(*horas)
            if faixa is None:
                return None
        if feriado:
            if observacao:
                return None
            observacao = "Feriados: fechado" if faixa is None else f"Feriados: {_horas(faixa)}"
        if citados & dias:
            return None
        citados |= dias
        for dia in dias:
            faixas[dia] = faixa
    try:
        return GradeLoja(tuple(faixas), observacao)
    except HorarioLojaInvalido:
        return None


# --- texto para o cliente ---------------------------------------------------------------------


def _nomes_dos_dias(dias: list[int]) -> str:
    if len(dias) == 1:
        return _NOMES[dias[0]]
    if len(dias) == 2:
        return f"{_NOMES[dias[0]]} e {_NOMES[dias[1]]}"
    return f"{_NOMES[dias[0]]} a {_NOMES[dias[-1]]}"


def _texto_da_grade(grade: GradeLoja) -> str:
    grupos: list[tuple[list[int], FaixaHorario | None]] = []
    for dia, faixa in enumerate(grade.dias):
        if grupos and grupos[-1][1] == faixa:
            grupos[-1][0].append(dia)
        else:
            grupos.append(([dia], faixa))
    partes = [
        f"{_nomes_dos_dias(dias)} fechado"
        if faixa is None
        else f"{_nomes_dos_dias(dias)}, {_faixa_legivel(faixa)}"
        for dias, faixa in grupos
    ]
    texto = "; ".join(partes)
    return texto[:1].upper() + texto[1:]


def texto_do_horario(mapa: Mapping[str, str], observacao: str = "") -> str:
    """O horario em frase para o cliente.

    Canonico: `Segunda a sexta, das 9h às 18h; sábado, das 9h às 13h; domingo fechado. Feriados:
    fechado`. Fora do padrao: `chave: valor; chave: valor` como a loja escreveu.
    """
    grade = GradeLoja.de_mapa(mapa)
    if grade is not None:
        corpo = _texto_da_grade(grade)
    else:
        corpo = "; ".join(f"{k.strip()}: {v.strip()}" for k, v in mapa.items() if k.strip())
    obs = observacao.strip()
    if corpo and obs:
        return f"{corpo}. {obs}"
    return corpo or obs
