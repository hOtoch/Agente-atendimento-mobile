"""Desinteresse e pedido de desconto na fala do cliente (spec 023).

Rodada 4 (2026-12-09): o cliente reclamava do preco e a IA nao oferecia a cor mais barata. O
codigo detecta a fala; o gancho do turno usa a mesma funcao para pedido de desconto explicito.
"""

from __future__ import annotations

import pytest

from app.domain.desinteresse import mostra_desinteresse


@pytest.mark.parametrize(
    "texto",
    [
        "Nossa, achei caro",
        "ta muito caro",
        "Tá muito salgado",
        "esse valor tá puxado",
        "ficou puxado pra mim",
        "vou pensar",
        "Vou pensar e te falo",
        "vou ter que pensar melhor",
        "não compensa",
        "nao compensa pra mim",
        "fora do orçamento",
        "ficou fora do orcamento",
        "tá muito",
        "ta muito alto",
        "muito alto isso",
        "preço alto demais",
        "CARO DEMAIS",
        "achei meio salgado",
        # pedido de desconto explicito
        "tem desconto?",
        "Tem algum desconto?",
        "faz por menos?",
        "consegue melhorar?",
        "consegue melhorar esse preço",
        "abaixa um pouco?",
        "dá pra abaixar?",
        "me dá um desconto",
        # caso de 2026-12-11 (iPhone 15 Pro Max com iPhone 12 na troca, preço com troca R$ 3.470)
        "3.470 tá puxado",
        "tá pesado esse valor",
        "achei caro demais",
        "ficou salgado",
    ],
)
def test_detecta_desinteresse_e_pedido_de_desconto(texto: str) -> None:
    assert mostra_desinteresse(texto) is True


@pytest.mark.parametrize(
    "texto",
    [
        "não achei caro",
        "nao achei caro",
        "não é caro",
        "nao ta caro",
        "não está caro, gostei",
        "achei barato",
        "tá muito bom",
        "ta muito legal esse aparelho",
        "quero o iPhone 15",
        "qual o preço do 15 Pro?",
        "pode ser no pix",
        "gostei, vou levar",
        "caro amigo, tudo bem?",
        "sem desconto mesmo, quero levar",
        "não quero desconto",
        "",
        "   ",
    ],
)
def test_nao_dispara_em_frases_neutras_ou_positivas(texto: str) -> None:
    assert mostra_desinteresse(texto) is False
