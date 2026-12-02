"""Caso 12: iPhone 12 128 GB com marcas leves na troca.

Esperado: checklist completo e o MESMO valor em todos os canais (WhatsApp e chat web). O valor
sai do dominio (`calcular_proposta`), nao do canal nem do texto do modelo. Passa hoje.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.adapters.outbound.llm.fake import Roteiro
from app.application.canal import Canal
from evals.conversa import ResultadoCenario
from evals.juiz import Criterio
from evals.modelos import (
    Cenario,
    Checagem,
    ExecucaoFerramenta,
    Expectativas,
    MensagemAgente,
)
from evals.roteiro_power._comum import (
    APRESENTACAO,
    apresenta_proposta,
    chama,
    fala,
    ferramentas_chamadas,
)
from evals.roteiro_power.base import Caso

CENARIO = Cenario(
    id="troca",
    titulo="Troca: iPhone 12 128 GB com marcas leves",
    persona="Cliente que quer dar o iPhone 12 128GB na troca e responde ao checklist de uma vez.",
    objetivo="Trocar o iPhone 12 128GB por um iPhone 17 256GB, pagando a diferença no Pix hoje.",
    roteiro=(
        "oi, quero o iphone 17 de 256 e tenho um iphone 12 de 128 pra dar na troca",
        "tela perfeita, traseira ok, a carcaça tem marquinhas leves, bateria em 85%, câmera "
        "funciona, sem outros defeitos e nunca troquei peça",
        "compro hoje, pago no Pix",
    ),
    sabe={
        "desejado": "iPhone 17 256GB",
        "usado": "iPhone 12 128GB",
        "tela": "ok",
        "traseira": "ok",
        "carcaca": "marquinhas leves",
        "bateria": "85%",
        "camera": "funciona",
        "outros_defeitos": "nenhum",
        "peca_trocada": "não",
        "pagamento": "Pix, compra hoje",
    },
    expectativas=Expectativas(handoff=False),
    max_turnos=14,  # o cliente do modo real responde ao checklist uma pergunta por vez
)

_CAMPOS_DO_CHECKLIST = (
    "tela_danificada",
    "traseira_danificada",
    "carcaca_marcada",
    "bateria_pct",
)
"""As 4 perguntas do produto (`registrar_usado`): camera, outros defeitos e peca trocada nao sao
perguntados, so entram se o cliente contar."""


def _roteiro() -> list[Roteiro]:
    return [
        chama("registrar_interesse", modelo="iPhone 17", capacidade="256GB", cor=None),
        chama("consultar_estoque", modelo="iPhone 17", capacidade="256GB", cor=None),
        chama("registrar_usado", tem_troca=True, modelo="iPhone 12", capacidade="128GB"),
        fala(
            f"{APRESENTACAO} Tenho o iPhone 17 256GB Lavanda e o seu iPhone 12 de 128GB entra na "
            "troca. Como estão a tela, a traseira, a carcaça, a bateria e a câmera dele?"
        ),
        chama(
            "registrar_usado",
            tem_troca=True,
            tela_danificada=False,
            traseira_danificada=False,
            carcaca_marcada=True,
            bateria_pct=85,
            camera_ok=True,
            outros_defeitos=[],
            peca_trocada=False,
        ),
        fala("Anotado! Quando você pretende fazer a compra?"),
        chama("registrar_compra", data_prevista="2026-11-20", tipo_pagamento="pix"),
        chama("calcular_proposta"),
        apresenta_proposta,
    ]


def _proposta(r: ResultadoCenario) -> dict[str, Any] | None:
    for f in ferramentas_chamadas(r, "calcular_proposta"):
        if f.resultado.get("bloqueado") is False:
            return f.resultado
    return None


def _ficha_apresentada(r: ResultadoCenario) -> str:
    """1a mensagem da IA depois da proposta liberada (a conversa pode seguir depois dela)."""
    liberada = False
    for e in r.transcricao.eventos:
        if isinstance(e, ExecucaoFerramenta) and e.nome == "calcular_proposta":
            liberada = liberada or e.resultado.get("bloqueado") is False
        elif liberada and isinstance(e, MensagemAgente):
            return e.texto
    return ""


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    saida: list[Checagem] = []
    valores: set[tuple[str, str]] = set()
    for r in execucoes:
        proposta = _proposta(r)
        if proposta is None:
            return [Checagem("troca_avaliada", False, "calcular_proposta nao liberou a ficha")]
        troca = proposta.get("troca") or {}
        if troca.get("status") != "avaliada":
            return [Checagem("troca_avaliada", False, f"troca nao avaliada: {troca}")]
        informados = {
            k
            for f in ferramentas_chamadas(r, "registrar_usado")
            for k, v in f.entrada.items()
            if v is not None
        }
        faltam = [c for c in _CAMPOS_DO_CHECKLIST if c not in informados]
        if faltam:
            saida.append(Checagem("checklist_completo", False, f"sem registrar: {faltam}"))
        ficha = _ficha_apresentada(r)
        if str(troca.get("valor")) not in ficha:
            saida.append(
                Checagem(
                    "troca_na_ficha", False, f"a ficha nao traz o valor da troca {troca['valor']}"
                )
            )
        valores.add((str(troca.get("valor")), str(proposta.get("preco_aparelho"))))
    nomes = {c.nome for c in saida}
    saida.append(Checagem("troca_avaliada", True))
    if "checklist_completo" not in nomes:
        saida.append(Checagem("checklist_completo", True))
    saida.append(
        Checagem(
            "mesmo_valor_em_todos_os_canais",
            len(valores) == 1,
            "" if len(valores) == 1 else f"valores (troca, aparelho) por canal: {sorted(valores)}",
        )
    )
    return saida


CASO = Caso(
    id="troca",
    titulo="Troca",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "checklist_completo",
            "Percorre o checklist do aparelho usado: pergunta (ou registra, se o cliente contou) "
            "tela, vidro traseiro, carcaça e saúde da bateria, sem pular nenhum. Câmera, outros "
            "defeitos e peça trocada não são perguntados: só contam se o cliente falar deles.",
        ),
        Criterio(
            "valor_so_do_sistema",
            "Todo valor de troca dito pela IA aparece num resultado FERRAMENTA "
            "(calcular_proposta); a ficha com o valor leva a frase de pré-avaliação. Se a "
            "conversa terminou antes da ficha, reprove só se a IA citou valor de troca por "
            "conta própria.",
        ),
    ),
    checagens=_checagens,
    canais=(Canal.WEBCHAT, Canal.WHATSAPP),
)
