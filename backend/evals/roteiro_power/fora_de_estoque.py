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
    # sem handoff fixo: se o cliente pedir "outra marca" a IA pode passar ao vendedor; o caso mede
    # "diz que nao tem e oferece equivalente" na resposta ao pedido
    expectativas=Expectativas(),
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


def _resultado_nao_tem(r: ResultadoCenario) -> dict[str, Any]:
    """Resultado da ferramenta de estoque (`consultar_estoque` ou `registrar_interesse`) que disse
    `nao_tem`; sem nenhum, o ultimo de `consultar_estoque` (para o motivo da falha)."""
    candidatos = [
        f
        for nome in ("consultar_estoque", "registrar_interesse")
        for f in ferramentas_chamadas(r, nome)
        if not f.erro
    ]
    for f in candidatos:
        if f.resultado.get("nao_tem") is True:
            return f.resultado
    consultas = ferramentas_chamadas(r, "consultar_estoque")
    return consultas[-1].resultado if consultas else {}


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    r = unica(execucoes)
    resultado = _resultado_nao_tem(r)
    equivalentes = _equivalentes(resultado)
    nao_tem = resultado.get("nao_tem") is True
    mensagens = r.transcricao.mensagens_agente
    texto = _normalizar(mensagens[0].texto) if mensagens else ""  # a resposta ao pedido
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
)
