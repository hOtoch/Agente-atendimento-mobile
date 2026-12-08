"""A IA nao presume uma troca que o cliente nao mencionou.

Caso real (2026-12-02): o cliente mandou so "ola" e a IA abriu com "vou ajudar você com a troca".
O foco da loja e a troca, mas quem diz se ha aparelho para dar e o cliente: a pergunta vem depois
que ele escolhe o aparelho. Enquanto a troca nao entrou na conversa (o cliente nao citou, a ficha
nao tem `tem_troca` e a IA ainda nao perguntou), uma AFIRMACAO sobre troca sai da resposta:
primeiro so a oracao ("e vou ajudar você com a troca"), senao a frase inteira. Perguntas ficam.
Se sobrar nada, a resposta fica como veio. Quando muda o texto, grava `saida_corrigida` com o tipo
`troca_presumida`.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, SaidaProcessada
from app.domain.evidencia import Assunto, fala_cita

EVENTO = "saida_corrigida"
_TROCA = re.compile(r"\btroc\w*", re.IGNORECASE)
_ORACAO = re.compile(
    r"\s*,?\s+e\s+(?:eu\s+)?(?:vou|posso|irei|quero|vamos|estou\s+aqui\s+para)\b[^.!?]*",
    re.IGNORECASE,
)
_FRASES = re.compile(r"[^.!?]+[.!?]*\s*")


def _troca_em_aberto(ctx: ContextoTurno, estado: EstadoAtendimento) -> bool:
    if estado.ficha.tem_troca is not None or estado.troca_perguntada:
        return False
    if Assunto.TROCA.value in estado.assuntos_perguntados:
        return False
    return not any(fala_cita(Assunto.TROCA, t) for t in ctx.textos)


def _sem_troca(frase: str) -> str:
    """A frase sem a afirmacao de troca: tira a oracao; se nao der, a frase toda."""
    if "?" in frase or not _TROCA.search(frase):
        return frase
    for oracao in _ORACAO.finditer(frase):
        limpa = frase[: oracao.start()] + frase[oracao.end() :]
        if _TROCA.search(oracao.group()) and not _TROCA.search(limpa):
            return limpa
    return ""


def tirar_troca_presumida(texto: str) -> str:
    """O texto sem as afirmacoes de troca; nunca vazio (sem sobra, volta o original)."""
    frases = _FRASES.findall(texto)
    limpo = "".join(_sem_troca(f) for f in frases).strip()
    return limpo or texto


async def processar(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    if not texto.strip() or not _troca_em_aberto(ctx, estado):
        return SaidaProcessada(texto=texto)
    novo = tirar_troca_presumida(texto)
    if novo == texto:
        return SaidaProcessada(texto=texto)
    return SaidaProcessada(texto=novo, eventos=((EVENTO, {"tipo": "troca_presumida"}),))
