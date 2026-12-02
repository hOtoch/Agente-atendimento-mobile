"""Rodada real (#111): "A loja nao abre aos domingos" e resposta certa e reprovava pela ordem."""

import pytest

from evals.roteiro_power.paralelas import _DOMINGO_FECHADO


@pytest.mark.parametrize(
    "texto",
    [
        "no domingo a loja nao abre.",
        "a loja nao abre aos domingos.",
        "domingo estamos fechados.",
        "aos domingos a loja fica fechada.",
    ],
)
def test_domingo_fechado_em_qualquer_ordem(texto: str) -> None:
    assert _DOMINGO_FECHADO.search(texto)


@pytest.mark.parametrize("texto", ["pode buscar no domingo sim!", "abrimos de segunda a sabado."])
def test_nao_confunde_com_domingo_aberto(texto: str) -> None:
    assert not _DOMINGO_FECHADO.search(texto)
