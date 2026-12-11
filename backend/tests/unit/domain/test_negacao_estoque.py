"""`modelos_negados`: os modelos que a frase da IA diz nao ter (spec 024, T6, issue #408).

Caso de 2026-12-09 (rodada 4): "nao temos iPhone 13 nem 14" com os dois no estoque.
"""

from __future__ import annotations

import pytest

from app.domain.negacao_estoque import modelos_negados
from app.domain.valores import ModeloAparelho


def _m(nome: str) -> ModeloAparelho:
    return ModeloAparelho.de(nome)


@pytest.mark.parametrize(
    ("frase", "esperado"),
    [
        ("Não temos iPhone 13 nem 14.", ["iPhone 13", "iPhone 14"]),
        ("No momento não temos o iPhone 15 Pro Max por aqui.", ["iPhone 15 Pro Max"]),
        ("Infelizmente não tenho iPhone 12 disponível.", ["iPhone 12"]),
        ("Não trabalhamos com iPhone 11, 12 e 13.", ["iPhone 11", "iPhone 12", "iPhone 13"]),
        ("Nao temos iphone 14 plus.", ["iPhone 14 Plus"]),
        ("Não temos o iPhone 13 ou o iPhone 14 hoje!", ["iPhone 13", "iPhone 14"]),
    ],
)
def test_negacao_de_modelo_sem_qualificador(frase: str, esperado: list[str]) -> None:
    assert modelos_negados(frase) == tuple(_m(n) for n in esperado)


@pytest.mark.parametrize(
    "frase",
    [
        "Não temos o iPhone 13 na cor azul.",  # a negacao e da cor, nao do modelo
        "Não temos o iPhone 13 de 256GB.",
        "Não temos iPhone 13 novo, só seminovo.",
        "Temos o iPhone 13 e o iPhone 14.",
        "Não sei se o iPhone 13 tem 5G.",
        "Não temos nenhum Galaxy S24 agora.",  # so iPhone entra
        "Você não tem o iPhone 13 ainda?",
    ],
)
def test_so_nega_o_modelo_inteiro(frase: str) -> None:
    assert modelos_negados(frase) == ()
