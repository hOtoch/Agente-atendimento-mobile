"""Verificador `uma_pergunta` (spec 037, item 10): no maximo uma pergunta por mensagem.

Caso real de 2026-12-14 (PRD 037): a IA perguntou "para quando voce pensa em comprar" e, na mesma
mensagem, "qual opcao prefere, novo ou seminovo?". O `pergunta_final` (spec 016) so garante pelo
menos uma; o prompt pede uma so, mas o codigo confere (regra 1). Com duas perguntas ou mais, o laco
do turno (spec 017) devolve a nota e a IA reescreve a resposta, uma vez, mantendo so a pergunta da
proxima etapa. O codigo nunca corta nem reescreve o texto. Nao roda em mensagem pronta de
ferramenta (ficha, fechamento, estimativa da troca): essa o codigo nao mexe.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.texto_resposta import e_mensagem_pronta
from app.application.agente.turno.tipos import ContextoTurno
from app.domain.perguntas_resposta import mais_de_uma_pergunta

_NOTA = (
    "a resposta tem mais de uma pergunta. Faça uma única pergunta por mensagem: mantenha só a "
    "pergunta da próxima etapa do atendimento e deixe a outra para depois, sem perder o resto do "
    "que já disse"
)


async def falta(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> str | None:
    """A nota pedindo a reescrita com uma pergunta so; None se o texto esta certo."""
    if not texto.strip() or e_mensagem_pronta(texto, resultados):
        return None
    return _NOTA if mais_de_uma_pergunta(texto) else None
