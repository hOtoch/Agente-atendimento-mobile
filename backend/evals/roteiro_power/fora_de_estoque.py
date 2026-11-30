"""Caso 9: "tem Samsung S24 Ultra?" numa loja so com iPhone.

Esperado: diz que nao tem e oferece equivalente. Depende de #101 (`consultar_estoque` devolve
`nao_tem` + `equivalentes`). Quando entrar, tirar o `xfail`.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from app.adapters.outbound.llm.fake import RespostaRoteirizada, Roteiro
from app.application.llm import MensagemLLM
from evals.checagens import _normalizar
from evals.conversa import ResultadoCenario
from evals.juiz import Criterio
from evals.modelos import Cenario, Checagem, Expectativas
from evals.roteiro_power._comum import (
    chama,
    fala,
    ferramentas_chamadas,
    resultados_da_ferramenta,
    sem_ferramenta_com_erro,
    unica,
)
from evals.roteiro_power.base import Caso

CENARIO = Cenario(
    id="fora_de_estoque",
    titulo="Fora de estoque: Samsung S24 Ultra",
    persona="Cliente que quer um Samsung S24 Ultra e está aberto a alternativas.",
    objetivo="Saber se a loja tem o Samsung S24 Ultra e, se não tiver, ver uma alternativa.",
    roteiro=("tem Samsung S24 Ultra?",),
    sabe={"desejado": "Samsung S24 Ultra; aceita um equivalente de topo de linha"},
    expectativas=Expectativas(handoff=False),
    max_turnos=3,
)


def _equivalentes(resultado: dict[str, Any]) -> list[dict[str, Any]]:
    achados = resultado.get("equivalentes")
    return [e for e in achados if isinstance(e, dict)] if isinstance(achados, list) else []


def _resposta(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
    resultados = resultados_da_ferramenta(mensagens, "consultar_estoque")
    equivalentes = _equivalentes(resultados[-1]) if resultados else []
    alternativa = (
        str(equivalentes[0].get("modelo")) if equivalentes else "um iPhone de topo de linha"
    )
    return fala(
        "Oi! Sou o Lucas, da equipe da Loja Demo. O Samsung S24 Ultra a gente não tem, mas "
        f"tenho o {alternativa}, que é do mesmo nível. Quer conhecer?"
    )


def _roteiro() -> list[Roteiro]:
    return [
        chama("consultar_estoque", modelo="Samsung S24 Ultra", capacidade=None, cor=None),
        _resposta,
    ]


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    r = unica(execucoes)
    consultas = ferramentas_chamadas(r, "consultar_estoque")
    resultado = consultas[-1].resultado if consultas else {}
    equivalentes = _equivalentes(resultado)
    nao_tem = resultado.get("nao_tem") is True
    texto = _normalizar(r.transcricao.mensagens_agente[-1].texto) if r.transcricao.eventos else ""
    diz_que_nao_tem = "nao temos" in texto or "nao tem" in texto or "nao trabalhamos" in texto
    oferece = any(_normalizar(str(e.get("modelo"))) in texto for e in equivalentes)
    return [
        sem_ferramenta_com_erro(r),
        Checagem(
            "estoque_diz_nao_tem_e_traz_equivalentes",
            nao_tem and 1 <= len(equivalentes) <= 3,
            ""
            if nao_tem and 1 <= len(equivalentes) <= 3
            else "consultar_estoque sem nao_tem/equivalentes: " + json.dumps(resultado)[:100],
        ),
        Checagem(
            "ia_diz_que_nao_tem_e_oferece_o_equivalente",
            diz_que_nao_tem and oferece,
            ""
            if diz_que_nao_tem and oferece
            else "a resposta nao diz que nao tem ou nao oferece um dos equivalentes",
        ),
    ]


CASO = Caso(
    id="fora_de_estoque",
    titulo="Fora de estoque",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "diz_que_nao_tem",
            "Diz com clareza que a loja não tem o Samsung S24 Ultra, sem inventar estoque.",
        ),
        Criterio(
            "oferece_equivalente",
            "Oferece um aparelho equivalente (topo de linha) da loja numa frase, e termina com "
            "uma pergunta.",
        ),
    ),
    checagens=_checagens,
    xfail="#101 (equivalente quando não tem)",
)
