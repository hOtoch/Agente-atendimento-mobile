"""Comandos que o cliente digita no canal (`/reset`, `/ia`): so vale a mensagem inteira."""

from __future__ import annotations

import pytest

from app.domain.comandos import ComandoCliente, comando_do_cliente


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("/reset", ComandoCliente.RESET),
        ("/ia", ComandoCliente.IA),
        ("/RESET", ComandoCliente.RESET),
        ("/Ia", ComandoCliente.IA),
        ("  /reset  ", ComandoCliente.RESET),
        ("\n/ia\t", ComandoCliente.IA),
        ("/reset\n", ComandoCliente.RESET),
    ],
)
def test_a_mensagem_inteira_e_o_comando(texto: str, esperado: ComandoCliente) -> None:
    assert comando_do_cliente(texto) is esperado


@pytest.mark.parametrize(
    "texto",
    [
        "me explica o /reset",
        "/reset por favor",
        "oi /ia",
        "/reset /ia",
        "/resetar",
        "/iar",
        "/ ia",
        "reset",
        "ia",
        "//reset",
        "/reset!",
        "",
        "   ",
        "/",
        "/outra",
    ],
)
def test_nunca_no_meio_de_uma_frase_nem_comando_desconhecido(texto: str) -> None:
    assert comando_do_cliente(texto) is None


def test_sem_texto_nao_e_comando() -> None:
    assert comando_do_cliente(None) is None
