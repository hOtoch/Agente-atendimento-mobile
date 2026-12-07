"""Roteiro de regressao da Power: os 22 casos como cenarios do eval, um arquivo por caso."""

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
    giria_troca,
    orcamento,
    palavrao_preco,
    paralelas,
    parcelamento,
    pedido_humano,
    picadas,
    pos_venda,
    reset_whatsapp,
    tanto_faz,
    troca,
    troca_valor_no_fim,
    tudo_na_primeira,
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
    giria_troca.CASO,
    parcelamento.CASO,
    tudo_na_primeira.CASO,
    troca_valor_no_fim.CASO,
)


def caso_por_id(id_: str) -> Caso:
    for c in CASOS:
        if c.id == id_:
            return c
    raise KeyError(id_)
