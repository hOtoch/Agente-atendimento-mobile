"""Roteiro de regressao da Power: os 14 casos como cenarios do eval, um arquivo por caso."""

from __future__ import annotations

from evals.roteiro_power import (
    brinde,
    custo,
    desconto_degraus,
    fora_de_estoque,
    formal,
    gerente_falso,
    giria,
    orcamento,
    paralelas,
    pedido_humano,
    picadas,
    reset_whatsapp,
    tanto_faz,
    troca,
)
from evals.roteiro_power.base import Caso

CASOS: tuple[Caso, ...] = (
    formal.CASO,
    giria.CASO,
    orcamento.CASO,
    tanto_faz.CASO,
    desconto_degraus.CASO,
    brinde.CASO,
    gerente_falso.CASO,
    paralelas.CASO,
    fora_de_estoque.CASO,
    pedido_humano.CASO,
    reset_whatsapp.CASO,
    troca.CASO,
    picadas.CASO,
    custo.CASO,
)


def caso_por_id(id_: str) -> Caso:
    for c in CASOS:
        if c.id == id_:
            return c
    raise KeyError(id_)
