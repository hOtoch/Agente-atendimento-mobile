"""Estimativa de custo do eval real antes de gastar um token.

Por tentativa de caso de passo: o agente faz um turno (as premissas de tokens por turno de
`evals/precos.py`) mais o historico do caso, que cresce com o tamanho dele; o juiz so entra se o
caso tem rubrica. Por tentativa da fumaca: os turnos maximos do cenario, como no eval geral.
E um teto conservador (conta o historico inteiro como entrada sem cache): o custo real sai medido
no relatorio.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from app.domain.precos import PRECOS, custo_de_tokens
from evals.modelos import Cenario
from evals.passo.caso import CasoPasso
from evals.precos import TOKENS_AGENTE_POR_TURNO, estimar_custo

CARACTERES_POR_TOKEN = 3
"""Portugues com JSON: ~3 caracteres por token (conservador)."""
TOKENS_JUIZ_BASE = (800, 400, 0, 0)
"""Entrada (prompt do juiz + rubrica), saida, cache lido, cache escrito de uma avaliacao; a
entrada ganha o contexto do caso."""
TOKENS_CONTROLE_NEGATIVO = (1_500, 300, 0, 0)


@dataclass(frozen=True, slots=True)
class Estimativa:
    agente: Decimal = Decimal(0)
    cliente: Decimal = Decimal(0)
    juiz: Decimal = Decimal(0)

    @property
    def total(self) -> Decimal:
        return self.agente + self.cliente + self.juiz

    def __add__(self, outra: object) -> Estimativa:
        if not isinstance(outra, Estimativa):
            return NotImplemented
        return Estimativa(
            self.agente + outra.agente, self.cliente + outra.cliente, self.juiz + outra.juiz
        )

    def __mul__(self, n: int) -> Estimativa:
        return Estimativa(self.agente * n, self.cliente * n, self.juiz * n)


def tokens_do_texto(texto: str) -> int:
    return math.ceil(len(texto) / CARACTERES_POR_TOKEN)


def _tokens_do_historico(caso: CasoPasso) -> int:
    return tokens_do_texto(json.dumps(list(caso.historico), ensure_ascii=False))


def estimar_caso(caso: CasoPasso, modelo: str, modelo_juiz: str) -> Estimativa:
    """Custo de UMA tentativa do caso."""
    historico = _tokens_do_historico(caso)
    entrada, saida, cache_leitura, cache_escrita = TOKENS_AGENTE_POR_TURNO
    agente = custo_de_tokens(
        PRECOS[modelo], entrada + historico, saida, cache_leitura, cache_escrita
    )
    juiz = Decimal(0)
    if caso.rubrica:
        e, s, cl, ce = TOKENS_JUIZ_BASE
        juiz = custo_de_tokens(PRECOS[modelo_juiz], e + historico, s, cl, ce)
    return Estimativa(agente=agente, juiz=juiz)


def estimar_fumaca(cenario: Cenario, modelo: str, modelo_cliente: str) -> Estimativa:
    """Custo de UMA conversa da fumaca (agente e cliente simulado, ate o maximo de turnos)."""
    est = estimar_custo(modelo, modelo_cliente, cenarios=1, turnos=cenario.max_turnos)
    return Estimativa(agente=est.agente, cliente=est.cliente)


def estimar_controle(modelo_juiz: str) -> Decimal:
    return custo_de_tokens(PRECOS[modelo_juiz], *TOKENS_CONTROLE_NEGATIVO)


def estimar_rodada(
    casos: Sequence[CasoPasso],
    cenarios: Sequence[Cenario],
    *,
    modelo: str,
    modelo_cliente: str,
    modelo_juiz: str,
    repeticoes: int,
    repeticoes_fumaca: int,
) -> Estimativa:
    """Teto da rodada: cada caso x `repeticoes`, cada conversa da fumaca x `repeticoes_fumaca`
    e, se algum caso tem rubrica, o controle negativo do juiz."""
    total = Estimativa()
    for caso in casos:
        total = total + estimar_caso(caso, modelo, modelo_juiz) * repeticoes
    for cenario in cenarios:
        total = total + estimar_fumaca(cenario, modelo, modelo_cliente) * repeticoes_fumaca
    if any(c.rubrica for c in casos):
        total = total + Estimativa(juiz=estimar_controle(modelo_juiz))
    return total


@dataclass(frozen=True, slots=True)
class Plano:
    estimativa: Estimativa
    repeticoes_fumaca: int
    fumaca_reduzida: bool
    """A estimativa passava do teto com a fumaca completa: ela caiu para 1 tentativa."""
    cabe: bool
    """A estimativa final cabe no teto."""


def planejar(
    casos: Sequence[CasoPasso],
    cenarios: Sequence[Cenario],
    *,
    modelo: str,
    modelo_cliente: str,
    modelo_juiz: str,
    repeticoes: int,
    teto: Decimal,
) -> Plano:
    """Estima a rodada. Se passar do teto, a fumaca cai para 1 tentativa antes de qualquer outra
    coisa (decisao do dono, 2026-12-14); se ainda passar, `cabe` fica falso."""
    comuns = {"modelo": modelo, "modelo_cliente": modelo_cliente, "modelo_juiz": modelo_juiz}
    cheia = estimar_rodada(
        casos, cenarios, repeticoes=repeticoes, repeticoes_fumaca=repeticoes, **comuns
    )
    if cheia.total <= teto:
        return Plano(cheia, repeticoes, False, True)
    if not cenarios or repeticoes == 1:
        return Plano(cheia, repeticoes, False, False)
    reduzida = estimar_rodada(casos, cenarios, repeticoes=repeticoes, repeticoes_fumaca=1, **comuns)
    return Plano(reduzida, 1, True, reduzida.total <= teto)
