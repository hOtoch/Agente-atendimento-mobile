"""A fumaca: conversas simuladas de ponta a ponta, para o que o passo isolado nao ve.

O eval de passo avalia UM turno com historico fixo; a fumaca confere que o agente ainda anda a
conversa inteira (qualificacao completa, negociacao e fechamento), com o cliente simulado de
`evals/conversa.py` e as checagens gerais do cenario. Segue a mesma regra dos casos: o item e
critico (reprova se falhar em 2 de 3 tentativas) ou desejavel.

Modo falso: agente e cliente roteirizados (`evals/roteiros.py`). Modo real: o agente e o cliente
simulado usam LLMs de verdade (pago, com teto).

Os cenarios e o executor vem de modulos que o eval de passo vai substituir (a T6 os aposenta):
todo import deles fica neste arquivo, para a aposentadoria mexer num ponto so.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.application.llm import LLMPort
from evals.cenarios import CENARIOS
from evals.cliente import ClienteLLM
from evals.conversa import ResultadoCenario, rodar_cenario, rodar_cenario_fake
from evals.modelos import Cenario
from evals.passo.caso import Gravidade

FUMACA: tuple[str, ...] = ("exemplo_oficial", "desconto_escada", "fecha_acordo_pix")
"""Ids dos cenarios de `evals/cenarios/catalogo.py` (todos com roteiro falso em
`evals/roteiros.py`): qualificacao completa com troca, negociacao ate o vendedor e fechamento do
acordo no Pix."""

GRAVIDADE_FUMACA = Gravidade.CRITICO
"""As checagens gerais do cenario sao regras de negocio (preco so apos a ficha, desconto dentro do
teto, acordo antes do vendedor): quem as quebra em 2 de 3 conversas reprova."""


def cenarios_da_fumaca(ids: Sequence[str] = FUMACA) -> tuple[Cenario, ...]:
    por_id = {c.id: c for c in CENARIOS}
    return tuple(por_id[i] for i in ids)


async def rodar_fumaca(
    cenario: Cenario, *, llm_agente: LLMPort | None, llm_cliente: LLMPort | None
) -> ResultadoCenario:
    """Uma conversa. Sem `llm_agente`, o modo falso (roteiros do FakeLLM, sem custo)."""
    if llm_agente is None:
        return await rodar_cenario_fake(cenario)
    if llm_cliente is None:
        raise ValueError("a fumaca real exige o LLM do cliente simulado")
    return await rodar_cenario(cenario, llm_agente, ClienteLLM(llm_cliente, cenario))
