"""Spec 060 (EQ-464): `so_marca` e `mais_novos`, as duas regras que limitam a lista de modelos.

Caso real de 2026-12-18 (producao): o cliente pediu "uma sugestao de iPhone" e a IA procurou o
modelo "iPhone"; o sistema entendeu um modelo ambiguo e devolveu os 35 iPhones do estoque.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.domain.estoque import MAX_MODELOS_OFERECIDOS, mais_novos, so_marca
from app.domain.valores import Dinheiro, ModeloAparelho


def _iphone(nome: str) -> ModeloAparelho:
    return ModeloAparelho.de(nome)


def _galaxy(nome: str) -> ModeloAparelho:
    return ModeloAparelho.de(nome, "Samsung")


def _reais(valor: int) -> Dinheiro:
    return Dinheiro(Decimal(valor))


def test_o_limite_de_modelos_oferecidos_e_tres() -> None:
    assert MAX_MODELOS_OFERECIDOS == 3


@pytest.mark.parametrize(
    ("texto", "marca"),
    [
        ("iPhone", "Apple"),
        ("iphone", "Apple"),
        ("um iphone", "Apple"),
        ("Apple", "Apple"),
        ("Samsung", "Samsung"),
        ("galaxy", "Samsung"),
        ("celular samsung", "Samsung"),
        ("um aparelho Samsung", "Samsung"),
        ("modelo de iPhone", "Apple"),
        ("smartphone Motorola", "Motorola"),
        ("  IPHONE  ", "Apple"),
    ],
)
def test_so_marca_devolve_a_marca(texto: str, marca: str) -> None:
    assert so_marca(texto) == marca


@pytest.mark.parametrize(
    "texto",
    [
        "iPhone 15",
        "Galaxy S",
        "Galaxy A",
        "A15",
        "iPhone Pro",
        "samsung a15",
        "celular",
        "um aparelho",
        "",
    ],
)
def test_so_marca_devolve_none_quando_cita_modelo_ou_nao_tem_marca(texto: str) -> None:
    assert so_marca(texto) is None


def test_mais_novos_pelo_ano_de_lancamento_do_mais_novo_ao_mais_antigo() -> None:
    modelos = [
        _iphone("iPhone 11"),
        _iphone("iPhone 15"),
        _iphone("iPhone 13"),
        _iphone("iPhone 14"),
    ]
    r = mais_novos(modelos, {})
    assert [m.nome for m in r] == ["iPhone 15", "iPhone 14", "iPhone 13"]


def test_mais_novos_compara_linhas_diferentes_pelo_ano_e_nao_pelo_numero() -> None:
    # A21 (2020) contra S24 (2024): o numero nao se compara entre linhas
    modelos = [_galaxy("Galaxy A21"), _galaxy("Galaxy S24"), _galaxy("Galaxy S22")]
    assert [m.nome for m in mais_novos(modelos, {})] == ["Galaxy S24", "Galaxy S22", "Galaxy A21"]


def test_mais_novos_com_menos_que_n_devolve_todos() -> None:
    modelos = [_iphone("iPhone 12"), _iphone("iPhone 15")]
    assert [m.nome for m in mais_novos(modelos, {})] == ["iPhone 15", "iPhone 12"]


def test_mais_novos_respeita_o_n_pedido() -> None:
    modelos = [_iphone("iPhone 11"), _iphone("iPhone 12"), _iphone("iPhone 13")]
    assert [m.nome for m in mais_novos(modelos, {}, n=1)] == ["iPhone 13"]


def test_empate_de_ano_pelo_maior_preco_no_estoque() -> None:
    # Galaxy S24 e S24 Plus sao do mesmo ano
    barato, caro = _galaxy("Galaxy S24"), _galaxy("Galaxy S24 Plus")
    r = mais_novos([barato, caro], {barato: _reais(3000), caro: _reais(4000)})
    assert r == [caro, barato]


def test_empate_de_ano_e_de_preco_pelo_nome() -> None:
    a, b = _galaxy("Galaxy S24 FE"), _galaxy("Galaxy S24 Plus")
    r = mais_novos([b, a], {a: _reais(3000), b: _reais(3000)})
    assert r == sorted(r, key=lambda m: m.nome)


def test_sem_ano_conhecido_fica_no_fim() -> None:
    desconhecido = ModeloAparelho.de("Zenfone 9", "Asus")
    novo, velho = _iphone("iPhone 15"), _iphone("iPhone 11")
    r = mais_novos([desconhecido, velho, novo], {desconhecido: _reais(9999)})
    assert r == [novo, velho, desconhecido]


def test_mais_novos_nao_repete_modelo() -> None:
    m = _iphone("iPhone 15")
    assert mais_novos([m, m], {}) == [m]
