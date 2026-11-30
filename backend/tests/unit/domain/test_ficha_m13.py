"""Ficha: `orcamento_max` e `uso` (M13), sem efeito nas pendencias."""

from __future__ import annotations

from decimal import Decimal

from app.domain.ficha import Ficha, pendencias
from app.domain.valores import Dinheiro


def test_orcamento_max_e_uso_padrao_e_sem_efeito_nas_pendencias() -> None:
    vazia = Ficha.vazia()
    assert vazia.orcamento_max is None and vazia.uso is None
    com = vazia.com(orcamento_max=Dinheiro(Decimal("3000.00")), uso="fotos e jogos")
    assert com.orcamento_max == Dinheiro(Decimal("3000.00")) and com.uso == "fotos e jogos"
    assert pendencias(com) == pendencias(vazia)


def test_ida_e_volta_com_orcamento_max_e_uso() -> None:
    ficha = Ficha.vazia().com(orcamento_max=Dinheiro(Decimal("2500.50")), uso="trabalho")
    assert Ficha.de_dict(ficha.para_dict()) == ficha


def test_ficha_antiga_sem_as_chaves_le_com_o_padrao() -> None:
    antigo = Ficha.vazia().para_dict()
    antigo.pop("orcamento_max", None)
    antigo.pop("uso", None)
    lida = Ficha.de_dict(antigo)
    assert lida.orcamento_max is None and lida.uso is None
