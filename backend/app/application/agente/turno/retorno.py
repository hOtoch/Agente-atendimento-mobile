"""Frase de retorno da IA (M21, #222; spec 054): depois que ela volta sozinha, a 1a resposta a diz.

O vendedor nao respondeu no prazo e a IA reassumiu (`application/retorno_ia.py`); o estado guarda a
`frase_retorno`, montada pelo dominio a partir dos horarios da loja. Ela e um FATO para a IA, nao um
texto que o codigo cola na resposta:

- `antes` (gancho de entrada): poe na mensagem de estado do turno a nota com o fato e a frase, para
  a IA dizer ao cliente com as palavras dela. Sem ordem de tamanho nem de pergunta;
- `falta` (verificador): confere se a resposta cumpriu. Cumpre se traz o horario da loja que esta na
  frase (ex.: "9h", "9h30", "9:00", "9 horas") OU uma mencao de que a IA segue o atendimento
  (sigo, continuo, seguimos, assumi, voltei, "por aqui"). Se nao, devolve a nota de reescrita;
- `processar` (gancho de saida): nao cola nada. So consome a `frase_retorno` do estado, para ela nao
  repetir no turno seguinte. O consumo passa para a entrega do texto na T6 (EQ-414).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada, SaidaProcessada

_HORARIO = re.compile(r"\b(\d{1,2})h(\d{2})?\b")
_MENCAO = re.compile(
    r"\b(?:sigo|seguimos|seguir|continuo|continuamos|continuar|assumi|reassumi|voltei|retomei)\b"
    r"|\bpor aqui\b"
)


def _sem_acento(texto: str) -> str:
    sem = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sem.casefold()


def _traz_horario(frase: str, texto: str) -> bool:
    """O texto traz o horario que a frase cita? False se a frase nao cita nenhum."""
    achado = _HORARIO.search(frase)
    if achado is None:
        return False
    hora = int(achado.group(1))
    minutos = achado.group(2)
    fim = r"(?:\s*h(?!\d)|\s*horas?\b|:00)" if minutos is None else rf"\s*(?:h|:)\s*{minutos}"
    grafia = re.compile(rf"(?<!\d)0?{hora}{fim}")
    return grafia.search(texto.casefold()) is not None


def _traz_mencao(texto: str) -> bool:
    return _MENCAO.search(_sem_acento(texto)) is not None


async def antes(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    frase = estado.frase_retorno
    if not frase:
        return ResultadoEntrada(estado=estado)
    nota = (
        "Você reassumiu o atendimento porque o vendedor não respondeu. "
        f"Diga isso ao cliente com as suas palavras: {frase}"
    )
    return ResultadoEntrada(estado=estado, notas=(nota,))


async def falta(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> str | None:
    frase = estado.frase_retorno
    if not frase or _traz_horario(frase, texto) or _traz_mencao(texto):
        return None
    return (
        "o atendimento voltou para você porque o vendedor não respondeu, e a resposta não diz isso "
        f"ao cliente. Diga com as suas palavras: {frase}"
    )


async def processar(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    if not estado.frase_retorno:
        return SaidaProcessada(texto=texto)
    return SaidaProcessada(texto=texto, estado=replace(estado, frase_retorno=None))
