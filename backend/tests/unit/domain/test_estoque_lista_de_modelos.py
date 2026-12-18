"""Spec 060 (EQ-464): `so_marca` e `mais_novos`, as duas regras que limitam a lista de modelos.

Caso real de 2026-12-18 (producao): o cliente pediu "uma sugestao de iPhone" e a IA procurou o
modelo "iPhone"; o sistema entendeu um modelo ambiguo e devolveu os 35 iPhones do estoque.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.domain.estoque import (
    MAX_MODELOS_OFERECIDOS,
    Condicao,
    ModeloAmbiguo,
    ModeloForaDoEstoque,
    ModeloResolvido,
    condicao_citada,
    mais_novos,
    resolver_modelo,
    so_marca,
)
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


# --- spec 062 (EQ-469): condicao e plural no so a marca, linhas Redmi e Poco ------------------


@pytest.mark.parametrize(
    ("texto", "marca"),
    [
        ("iPhone seminovo", "Apple"),
        ("iPhone novo", "Apple"),
        ("iphone usado", "Apple"),
        ("iphones", "Apple"),
        ("iPhones seminovos", "Apple"),
        ("um iphone semi novo", "Apple"),
        ("iPhone lacrado", "Apple"),
        ("iphone usada", "Apple"),
        ("samsungs", "Samsung"),
        ("xiaomis", "Xiaomi"),
        ("celular samsung novo", "Samsung"),
    ],
)
def test_so_marca_ignora_condicao_e_plural(texto: str, marca: str) -> None:
    assert so_marca(texto) == marca


@pytest.mark.parametrize(
    "texto", ["Redmi", "redmi", "Poco", "poco", "xiaomi redmi", "Redmi novo", "iPhone 15 novo"]
)
def test_so_marca_nao_aceita_as_linhas_redmi_e_poco(texto: str) -> None:
    assert so_marca(texto) is None


def test_so_a_condicao_nao_e_marca() -> None:
    assert so_marca("seminovo") is None
    assert so_marca("novo") is None


@pytest.mark.parametrize(
    ("texto", "condicao"),
    [
        ("iPhone seminovo", Condicao.SEMINOVO),
        ("iphone semi novo", Condicao.SEMINOVO),
        ("iPhones seminovos", Condicao.SEMINOVO),
        ("iphone usado", Condicao.SEMINOVO),
        ("iphone usada", Condicao.SEMINOVO),
        ("iPhone novo", Condicao.NOVO),
        ("iPhones novos", Condicao.NOVO),
        ("iphone lacrado", Condicao.NOVO),
        ("iPhone", None),
        ("iphones", None),
        ("iPhone 15", None),
        ("iPhone novo ou seminovo", None),
        ("", None),
    ],
)
def test_condicao_citada(texto: str, condicao: Condicao | None) -> None:
    assert condicao_citada(texto) is condicao


def test_condicao_citada_nao_confunde_nova_com_novo_em_outras_palavras() -> None:
    assert condicao_citada("renovado") is None
    assert condicao_citada("novidade") is None


def test_resolver_modelo_so_a_marca_com_um_modelo_resolve() -> None:
    galaxy = _galaxy("Galaxy S23")
    r = resolver_modelo("Samsung", [galaxy, _iphone("iPhone 15")])
    assert r == ModeloResolvido(galaxy)


def test_resolver_modelo_so_a_marca_com_dois_ou_mais_fica_ambiguo() -> None:
    a, b = _galaxy("Galaxy S23"), _galaxy("Galaxy A15")
    r = resolver_modelo("Samsung", [a, b, _iphone("iPhone 15")])
    assert isinstance(r, ModeloAmbiguo)
    assert set(r.candidatos) == {a, b}


def test_resolver_modelo_so_a_marca_com_condicao_tambem_fica_ambiguo() -> None:
    r = resolver_modelo("iPhone seminovo", [_iphone("iPhone 11x"), _iphone("iPhone 15x")])
    assert isinstance(r, ModeloAmbiguo)


def test_resolver_modelo_so_a_marca_sem_nenhum_fica_fora_do_estoque() -> None:
    assert resolver_modelo("Samsung", [_iphone("iPhone 15")]) == ModeloForaDoEstoque()


def test_resolver_modelo_redmi_casa_pela_linha() -> None:
    redmis = [ModeloAparelho.de(n, "Xiaomi") for n in ("Redmi Note 13", "Redmi Note 12")]
    r = resolver_modelo("Redmi", [*redmis, _iphone("iPhone 15")])
    assert isinstance(r, ModeloAmbiguo)
    assert set(r.candidatos) == set(redmis)


def test_resolver_modelo_redmi_casa_mesmo_com_a_marca_no_nome_do_estoque() -> None:
    redmis = [ModeloAparelho.de(n, "Xiaomi") for n in ("Xiaomi Redmi Note 13", "Xiaomi Poco X6")]
    r = resolver_modelo("Redmi", redmis)
    assert r == ModeloResolvido(redmis[0])
    assert resolver_modelo("Poco", redmis) == ModeloResolvido(redmis[1])
