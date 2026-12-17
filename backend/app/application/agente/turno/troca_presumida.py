"""A IA nao presume uma troca que o cliente nao mencionou (spec 054: conferencia, sem corte).

Caso real (2026-12-02): o cliente mandou so "ola" e a IA abriu com "vou ajudar você com a troca".
O foco da loja e a troca, mas quem diz se ha aparelho para dar e o cliente: a pergunta vem depois
que ele escolhe o aparelho. Enquanto a troca nao entrou na conversa (o cliente nao citou, a ficha
nao tem `tem_troca` e a IA ainda nao perguntou), uma AFIRMACAO sobre troca na resposta e uma
falta: o verificador `falta` pede a IA que reescreva. O codigo nao corta mais a oracao nem a
frase (antes da spec 054 cortava); perguntas sobre troca nao contam.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, SaidaProcessada
from app.domain.evidencia import Assunto, fala_cita

_TROCA = re.compile(r"\btroc\w*", re.IGNORECASE)
_FRASES = re.compile(r"[^.!?]+[.!?]*\s*")


def _troca_em_aberto(ctx: ContextoTurno, estado: EstadoAtendimento) -> bool:
    if estado.ficha.tem_troca is not None or estado.troca_perguntada:
        return False
    if Assunto.TROCA.value in estado.assuntos_perguntados:
        return False
    return not any(fala_cita(Assunto.TROCA, t) for t in ctx.textos)


def _afirma_troca(texto: str) -> bool:
    """Alguma frase que nao e pergunta fala de troca."""
    return any("?" not in f and _TROCA.search(f) for f in _FRASES.findall(texto))


async def falta(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> str | None:
    """Verificador: a resposta afirma troca e o cliente ainda nao falou de troca."""
    if not texto.strip() or not _troca_em_aberto(ctx, estado) or not _afirma_troca(texto):
        return None
    return "o cliente ainda não falou de troca; não afirme nada sobre troca"


async def processar(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    """Gancho de saida mantido so para o `turno/__init__.py` (a T6 desliga): nao corta mais."""
    return SaidaProcessada(texto=texto)
