"""A regua do eval de passo, em funcoes puras: o que cada caso decide e o que cai na `main`.

- Critico: reprova se falhou em 2 tentativas (a regra "2 de 3"); com uma so tentativa executada
  (a fumaca reduzida, ou o teto cortou o resto), uma falha ja reprova.
- Desejavel: nunca bloqueia; so a queda da taxa contra a linha de base aparece (`quedas`).
- `xfail`: falhar e o esperado (`FALHA_ESPERADA`); passar em todas as tentativas e `XPASS`, que
  bloqueia para lembrar de tirar a marca.
- `None` numa tentativa = nao executou (teto, falha nossa): nunca reprova.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from evals.passo.caso import CasoPasso, Gravidade

FALHAS_PARA_REPROVAR = 2
"""Falhas que reprovam um critico (ou todas as executadas, se executou menos que isso)."""
TOLERANCIA = 1e-9


class Situacao(StrEnum):
    APROVADO = "aprovado"
    REPROVADO = "reprovado"
    FALHA_ESPERADA = "falha_esperada"
    XPASS = "xpass"
    NAO_EXECUTADO = "nao_executado"


@dataclass(frozen=True, slots=True)
class Queda:
    caso_id: str
    base: float
    atual: float


def bloqueia(situacao: Situacao) -> bool:
    """So o critico reprovado e o XPASS viram saida 1."""
    return situacao in (Situacao.REPROVADO, Situacao.XPASS)


def taxa(tentativas: Sequence[bool | None]) -> float | None:
    """Fracao de tentativas aprovadas entre as executadas; `None` se nenhuma executou."""
    executadas = [t for t in tentativas if t is not None]
    if not executadas:
        return None
    return round(sum(executadas) / len(executadas), 4)


def decidir(gravidade: Gravidade, xfail: str | None, tentativas: Sequence[bool | None]) -> Situacao:
    """A decisao de qualquer item com gravidade e `xfail` (caso de passo ou conversa da fumaca)."""
    executadas = [t for t in tentativas if t is not None]
    if not executadas:
        return Situacao.NAO_EXECUTADO
    falhas = sum(1 for t in executadas if not t)
    if xfail:
        return Situacao.FALHA_ESPERADA if falhas else Situacao.XPASS
    if gravidade is Gravidade.CRITICO and falhas >= min(FALHAS_PARA_REPROVAR, len(executadas)):
        return Situacao.REPROVADO
    return Situacao.APROVADO


def decidir_caso(caso: CasoPasso, tentativas: Sequence[bool | None]) -> Situacao:
    return decidir(caso.gravidade, caso.xfail, tentativas)


def comparar_linha_de_base(
    atual: Mapping[str, float], base: Mapping[str, float] | None
) -> list[Queda]:
    """Casos cuja taxa caiu em relacao a linha de base. Caso novo (fora da base) nao compara;
    sem linha de base, nao ha comparacao. Em ordem de id."""
    if not base:
        return []
    return [
        Queda(caso_id, base[caso_id], atual[caso_id])
        for caso_id in sorted(atual)
        if caso_id in base and atual[caso_id] < base[caso_id] - TOLERANCIA
    ]
