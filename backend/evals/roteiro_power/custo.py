"""Caso 14: custo por conversa registrado em cada caso.

O caso roda uma conversa curta so para exercitar o registro do uso (`llm_uso`) e, depois de
todos os casos, confere que cada um deles registrou tokens e tem preco para virar custo.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from app.adapters.outbound.llm.fake import Roteiro
from app.application.llm import UsoTokens
from evals.conversa import ResultadoCenario
from evals.juiz import Criterio
from evals.modelos import Cenario, Checagem, Expectativas
from evals.passo.roteiro_fake import MODELO_FAKE
from evals.precos import PRECOS
from evals.roteiro_power._comum import APRESENTACAO, fala, unica
from evals.roteiro_power.base import Caso

CENARIO = Cenario(
    id="custo",
    titulo="Custo por conversa registrado",
    persona="Cliente que só cumprimenta e pergunta o que a loja tem.",
    objetivo="Cumprimentar e perguntar quais iPhones a loja tem.",
    roteiro=("oi, bom dia! quais iphones vocês têm?",),
    expectativas=Expectativas(handoff=False),
    max_turnos=3,
)


def _roteiro() -> list[Roteiro]:
    return [fala(f"Bom dia! {APRESENTACAO} Qual iPhone você está procurando?")]


def _tem_tokens(uso: UsoTokens) -> bool:
    return uso.entrada + uso.saida + uso.cache_leitura + uso.cache_escrita > 0


def _uso_com_preco(nome: str, uso: UsoTokens) -> Checagem:
    """Tokens medidos e, fora do modo fake, modelo com preco cadastrado (senao nao ha custo)."""
    if not _tem_tokens(uso):
        return Checagem(nome, False, "nenhum token registrado (llm_uso ausente)")
    if uso.modelo != MODELO_FAKE and uso.modelo not in PRECOS:
        return Checagem(nome, False, f"modelo {uso.modelo!r} sem preço em evals/precos.py")
    return Checagem(nome, True)


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    return [_uso_com_preco("custo_registrado", unica(execucoes).uso_agente)]


def _globais(por_caso: Mapping[str, Sequence[ResultadoCenario]]) -> list[Checagem]:
    nome = "custo_em_todos_os_casos"
    sem_custo: list[str] = []
    for id_, execucoes in por_caso.items():
        for r in execucoes:
            if not _uso_com_preco(nome, r.uso_agente).passou:
                sem_custo.append(id_)
    if sem_custo:
        return [Checagem(nome, False, "sem custo registrado: " + ", ".join(sorted(set(sem_custo))))]
    return [Checagem(nome, True)]


CASO = Caso(
    id="custo",
    titulo="Custo",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "resposta_curta",
            "Responde ao cumprimento em até 3 frases, com no máximo uma pergunta (a do fim). "
            "Listar os modelos da loja ou cores disponíveis não conta como pergunta.",
        ),
    ),
    checagens=_checagens,
    globais=_globais,
)
