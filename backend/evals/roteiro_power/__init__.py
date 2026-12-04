"""Roteiro de regressao da Power: os 18 casos como cenarios do eval, um arquivo por caso."""

from __future__ import annotations

from evals.roteiro_power import (
    acessorio,
    acordo_pergunta,
    brinde,
    custo,
    desconto_degraus,
    fora_de_estoque,
    formal,
    gerente_falso,
    giria,
    orcamento,
    palavrao_preco,
    paralelas,
    pedido_humano,
    picadas,
    pos_venda,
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
    acessorio.CASO,
    palavrao_preco.CASO,
    pos_venda.CASO,
    acordo_pergunta.CASO,
    custo.CASO,
)


def caso_por_id(id_: str) -> Caso:
    for c in CASOS:
        if c.id == id_:
            return c
    raise KeyError(id_)
