"""Frase de retorno da IA (M21, #222): depois que ela volta sozinha, a 1a resposta a traz.

O vendedor nao respondeu no prazo e a IA reassumiu (`application/retorno_ia.py`); o estado guarda a
`frase_retorno`, montada pelo dominio a partir dos horarios da loja. O LLM nao a conhece: este
gancho a poe no comeco da resposta (se o texto ja a traz, nao repete) e limpa o campo, para ela
sair uma vez so. Quando poe a frase, grava `saida_corrigida` com o tipo `frase_retorno`. Roda
antes da `validacao_saida`.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, SaidaProcessada

EVENTO = "saida_corrigida"
_SO_PALAVRAS = re.compile(r"[\W_]+")


def _normalizar(texto: str) -> str:
    return _SO_PALAVRAS.sub(" ", texto.casefold()).strip()


async def processar(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    frase = estado.frase_retorno
    if not frase:
        return SaidaProcessada(texto=texto)
    ja_disse = _normalizar(frase) in _normalizar(texto)
    novo = texto if ja_disse else f"{frase}\n\n{texto}".strip()
    eventos = () if ja_disse else ((EVENTO, {"tipo": "frase_retorno"}),)
    return SaidaProcessada(texto=novo, eventos=eventos, estado=replace(estado, frase_retorno=None))
