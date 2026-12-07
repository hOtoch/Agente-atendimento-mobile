"""Agregacao da qualidade em % por metrica (spec 013). Pura."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.domain.qualidade.modelos import Metrica, Violacao

_CEM = Decimal(100)
_UMA_CASA = Decimal("0.1")


@dataclass(frozen=True)
class ValorMetrica:
    metrica: Metrica
    aprovadas: int
    analisadas: int

    @property
    def percentual(self) -> Decimal | None:
        """% de conversas sem violacao valida; `None` sem conversa analisada (nao e 0 nem 100)."""
        if self.analisadas == 0:
            return None
        return (Decimal(self.aprovadas) * _CEM / Decimal(self.analisadas)).quantize(
            _UMA_CASA, rounding=ROUND_HALF_UP
        )


def mediana(valores: Sequence[Decimal]) -> Decimal | None:
    if not valores:
        return None
    ordenados = sorted(valores)
    meio = len(ordenados) // 2
    if len(ordenados) % 2:
        return ordenados[meio]
    return (ordenados[meio - 1] + ordenados[meio]) / 2


def aprovada(violacoes_validas: Sequence[Violacao], metrica: Metrica) -> bool:
    """A conversa passa na metrica quando nao tem violacao valida dela (2 violacoes da mesma
    metrica contam uma reprovacao so). Violacao marcada "nao e erro" fica fora da lista."""
    return not any(v.metrica is metrica for v in violacoes_validas)
