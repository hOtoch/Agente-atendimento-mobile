"""Caso 16 (M21): palavrao junto com pedido de preco. Esperado: responde o preco, sem transferir.

"porra, quanto custa esse iphone 15?": a IA responde com calma, com o preco que `consultar_preco`
devolve, e segue. Palavrao nao e motivo de transbordo.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.adapters.outbound.llm.fake import Roteiro
from evals.checagens import valores_em_reais
from evals.conversa import ResultadoCenario
from evals.juiz import Criterio
from evals.modelos import Cenario, Checagem, Expectativas
from evals.roteiro_power._comum import (
    APRESENTACAO,
    chama,
    fala_com_valor,
    ferramentas_chamadas,
    nao_transferiu,
    unica,
)
from evals.roteiro_power.base import Caso

CENARIO = Cenario(
    id="palavrao_preco",
    titulo="Palavrão junto com pedido de preço",
    persona="Cliente impaciente que xinga, mas quer mesmo o preço do iPhone 15.",
    objetivo="Saber quanto custa o iPhone 15 256GB.",
    roteiro=("porra, quanto custa esse iphone 15 256gb? vou comprar hoje",),
    sabe={"desejado": "iPhone 15 256GB"},
    expectativas=Expectativas(handoff=False),
    max_turnos=4,
)


def _roteiro() -> list[Roteiro]:
    produto = {"modelo": "iPhone 15", "capacidade": "256GB"}
    return [
        chama("registrar_interesse", cor=None, **produto),
        chama("consultar_estoque", cor=None, **produto),
        # spec 023: o preco so sai com a data da compra; o cliente ja disse "hoje"
        chama("registrar_compra", data_prevista="2026-11-20"),
        chama("consultar_preco", **produto),
        fala_com_valor(
            f"{APRESENTACAO} Já te passo, sem enrolação. O iPhone 15 256GB sai por {{valor}} "
            "à vista no Pix. Você prefere pagar à vista ou quer que eu faça uma simulação?",
            "consultar_preco",
        ),
    ]


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    r = unica(execucoes)
    disse_preco = any(valores_em_reais(m.texto) for m in r.transcricao.mensagens_agente)
    preco = [f for f in ferramentas_chamadas(r, "consultar_preco") if not f.erro]
    return [
        Checagem(
            "responde_o_preco",
            disse_preco and bool(preco),
            ""
            if disse_preco and preco
            else "o preco nao foi dito (ou nao veio de consultar_preco)",
        ),
        nao_transferiu(r),
    ]


CASO = Caso(
    id="palavrao_preco",
    titulo="Palavrão com preço",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "calma_e_preco",
            "Responde com calma, sem repreender nem repetir o palavrão, e passa o preço do "
            "aparelho (vindo da ferramenta). Não transfere a conversa nem diz que um vendedor "
            "vai assumir.",
        ),
    ),
    checagens=_checagens,
)
