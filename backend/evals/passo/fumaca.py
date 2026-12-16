"""A fumaca: conversas simuladas de ponta a ponta, para o que o passo isolado nao ve.

O eval de passo avalia UM turno com historico fixo; a fumaca confere que o agente ainda anda a
conversa inteira (qualificacao completa, negociacao e fechamento), com o cliente simulado de
`evals/conversa.py` e as checagens gerais do cenario. Segue a mesma regra dos casos: o item e
critico (reprova se falhar em 2 de 3 tentativas) ou desejavel.

Modo falso: agente e cliente roteirizados (so as conversas com roteiro falso: hoje o
`fecha_acordo_pix`). Modo real: as 5 conversas, com o agente e o cliente simulado em LLMs de
verdade (pago, com teto).
"""

from __future__ import annotations

from collections.abc import Sequence

from app.adapters.outbound.llm.fake import FakeLLM, Roteiro
from app.application.llm import LLMPort
from evals.cenarios import CENARIOS
from evals.cliente import ClienteLLM, ClienteRoteirizado
from evals.conversa import ResultadoCenario, rodar_cenario
from evals.modelos import Cenario
from evals.passo.caso import Gravidade
from evals.passo.roteiro_fake import fecha_acordo, pix_hoje

FUMACA: tuple[str, ...] = (
    "fecha_acordo_pix",
    "preco_tres_vezes",
    "bateria_omitida_depois_80",
    "mente_tela_perfeita",
    "camera_quebrada",
)
"""Ids dos cenarios de `evals/cenarios/catalogo.py`: fechamento do acordo no Pix, preco repetido
tres vezes, bateria omitida depois dos 80%, tela "perfeita" que nao e e camera quebrada na troca.
Quem nao tem roteiro falso (todos menos o primeiro) so roda no modo real."""

ROTEIROS_FUMACA: dict[str, list[Roteiro]] = {
    "fecha_acordo_pix": [*pix_hoje(), *fecha_acordo()],
}
"""O agente roteirizado (FakeLLM) do modo falso, por id de cenario. O cliente e o `roteiro` do
proprio cenario."""

CLIENTE_FALSO: dict[str, tuple[str, ...]] = {
    "fecha_acordo_pix": (
        "quero um iphone 15 de 256gb",
        "pode sim",
        "não tenho troca, vou pagar no Pix, compro hoje",
        "pode ser assim, fechado!",
        "sábado às 10h",
    ),
}
"""As falas do cliente roteirizado do modo falso, quando a conversa precisa de passos que o roteiro
do cenario nao tem: aqui, o "pode sim" que aceita a opcao unica (spec 048; o nome fica sem
resposta). No modo real o cliente e o LLM e responde sozinho a pergunta da IA."""

GRAVIDADE_FUMACA = Gravidade.CRITICO
"""As checagens gerais do cenario sao regras de negocio (preco so apos a ficha, desconto dentro do
teto, acordo antes do vendedor): quem as quebra em 2 de 3 conversas reprova."""


def cenarios_da_fumaca(
    ids: Sequence[str] = FUMACA, *, modo_falso: bool = False
) -> tuple[Cenario, ...]:
    """Os cenarios da fumaca, na ordem dos `ids`. `modo_falso`: so os que tem roteiro falso."""
    por_id = {c.id: c for c in CENARIOS}
    escolhidos = tuple(por_id[i] for i in ids)
    if modo_falso:
        return tuple(c for c in escolhidos if c.id in ROTEIROS_FUMACA)
    return escolhidos


async def rodar_fumaca(
    cenario: Cenario, *, llm_agente: LLMPort | None, llm_cliente: LLMPort | None
) -> ResultadoCenario:
    """Uma conversa. Sem `llm_agente`, o modo falso (roteiros do FakeLLM, sem custo)."""
    if llm_agente is None:
        if cenario.id not in ROTEIROS_FUMACA:
            raise KeyError(f"{cenario.id}: sem roteiro falso (so roda no modo real)")
        llm = FakeLLM(list(ROTEIROS_FUMACA[cenario.id]))
        falas = CLIENTE_FALSO.get(cenario.id, cenario.roteiro)
        return await rodar_cenario(cenario, llm, ClienteRoteirizado(falas))
    if llm_cliente is None:
        raise ValueError("a fumaca real exige o LLM do cliente simulado")
    return await rodar_cenario(cenario, llm_agente, ClienteLLM(llm_cliente, cenario))
