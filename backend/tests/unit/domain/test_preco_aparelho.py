"""Preco do aparelho em ate 2 mensagens: `pede_preco` e `liberar_preco_aparelho` (dominio puro)."""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.domain.preco_aparelho import (
    PEDIDOS_PARA_LIBERAR,
    liberar_preco_aparelho,
    pede_preco,
)


@pytest.mark.parametrize(
    "texto",
    [
        "quanto tá o iPhone?",
        "Quanto custa o 15 pro max?",
        "qnt é o 15?",
        "qto ta o 13 de 128",
        "qual o valor do iPhone 16?",
        "valor à vista do 15 Pro Max 256 GB seminovo",
        "me passa o preço do 14",
        "Qual o PREÇO?",
        "tá quanto o 15?",
        "ta quanto o seminovo",
        "por quanto sai o 15?",
        "o 16 sai por quanto?",
        "quanto fica o 16 em 10x?",
        "e o preco dele?",
        "esse custa quanto",
        "quanto sai o 13",
    ],
)
def test_pede_preco_reconhece_o_pedido(texto: str) -> None:
    assert pede_preco(texto) is True


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "   ",
        "oi, boa tarde",
        "queria um iPhone 15",
        "256GB, preto",
        "em quantas vezes eu posso parcelar?",
        "quanto tempo demora para fechar?",
        "quantos GB tem o 15?",
        "o valor da minha troca eu já sei",
        "quanto vale o meu iPhone 13?",
        "vou pagar no pix",
        "customizar a capinha",
    ],
)
def test_pede_preco_ignora_o_que_nao_e_pedido_de_preco(texto: str) -> None:
    assert pede_preco(texto) is False


@pytest.mark.parametrize(
    ("produto_definido", "pedidos", "esperado"),
    [
        (False, 0, False),
        (False, 1, False),
        (False, 2, True),
        (False, 3, True),
        (True, 0, True),
        (True, 1, True),
        (True, 2, True),
    ],
)
def test_liberar_preco_aparelho_tabela(
    produto_definido: bool, pedidos: int, esperado: bool
) -> None:
    assert liberar_preco_aparelho(produto_definido, pedidos) is esperado


def test_o_limite_de_pedidos_e_dois() -> None:
    assert PEDIDOS_PARA_LIBERAR == 2


@given(st.booleans(), st.integers(min_value=0, max_value=1000))
def test_liberar_preco_aparelho_e_monotono(produto_definido: bool, pedidos: int) -> None:
    liberado = liberar_preco_aparelho(produto_definido, pedidos)
    assert liberado == (produto_definido or pedidos >= 2)
    # mais pedidos ou produto definido nunca tiram a liberacao
    assert liberar_preco_aparelho(produto_definido, pedidos + 1) >= liberado
    assert liberar_preco_aparelho(True, pedidos) is True


@settings(deadline=None)  # o prazo padrao (200 ms) estourava com a maquina carregada
@given(st.text(max_size=200))
def test_pede_preco_nunca_levanta(texto: str) -> None:
    assert pede_preco(texto) in (True, False)
