"""Regra unica da conversa de teste (spec 057): webchat e o Simulador do painel."""

from __future__ import annotations

import pytest

from app.application.canal import Canal
from app.application.simulador.conversa_de_teste import CANAIS_DE_TESTE, e_conversa_de_teste


def test_webchat_e_conversa_de_teste() -> None:
    assert e_conversa_de_teste(Canal.WEBCHAT)


@pytest.mark.parametrize("canal", [Canal.WHATSAPP, Canal.INSTAGRAM])
def test_canais_de_cliente_real_nao_sao_de_teste(canal: Canal) -> None:
    assert not e_conversa_de_teste(canal)


def test_so_o_webchat_esta_na_lista() -> None:
    assert frozenset({Canal.WEBCHAT}) == CANAIS_DE_TESTE
