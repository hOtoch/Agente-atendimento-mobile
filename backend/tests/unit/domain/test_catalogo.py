"""Catalogo: normalizacao de cor, escassez verdadeira e equivalentes quando nao tem (sem IO)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.domain.catalogo import (
    ULTIMAS_UNIDADES_MAX,
    Faixa,
    equivalentes,
    faixa_do_modelo,
    inferir_marca,
    normalizar_cor,
    ultimas_unidades,
)
from app.domain.estoque import Condicao, ItemEstoque
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

IP15 = ModeloAparelho.de("iPhone 15")
IP16_PRO = ModeloAparelho.de("iPhone 16 Pro")


# --- normalizar_cor ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("Deserte Titanium", "Desert Titanium"),  # erro de digitacao vindo do ERP
        ("desert titanium", "Desert Titanium"),
        ("Titânio Deserto", "Desert Titanium"),  # portugues
        ("titanio natural", "Natural Titanium"),
        ("Titanium Natural", "Natural Titanium"),  # ordem trocada
        ("Tit. Natural", "Natural Titanium"),  # abreviacao
        ("  PRETO  ", "Black"),
        ("Branco", "White"),
        ("Azul Sierra", "Sierra Blue"),
        ("Rosa", "Pink"),
        ("Midnigth", "Midnight"),  # digitacao
        ("Cinza Espacial", "Space Gray"),
        ("Space Grey", "Space Gray"),
    ],
)
def test_normalizar_cor_aliases_e_digitacao(texto: str, esperado: str) -> None:
    r = normalizar_cor(texto, IP15)
    assert r.nome == esperado
    assert r.conhecida


def test_cor_com_modelo_usa_a_paleta_oficial_do_modelo() -> None:
    # "Preto" no 16 Pro e o titanio preto; no 15 comum e so Black
    assert normalizar_cor("Preto", IP16_PRO).nome == "Black Titanium"
    assert normalizar_cor("Preto", IP15).nome == "Black"
    # nome explicito do fabricante nao e trocado por outro da paleta
    assert normalizar_cor("Silver", IP16_PRO).nome == "Silver"


def test_cor_desconhecida_fica_como_veio_e_nao_e_corrigida_a_forca() -> None:
    r = normalizar_cor("  Xablau   Cintilante ", IP15)
    assert r.nome == "Xablau Cintilante"
    assert not r.conhecida
    assert r.informada


def test_cor_ambigua_entre_duas_canonicas_fica_desconhecida() -> None:
    # "Blu" esta a 1 de edicao de "Blue" e de "Blu"... mas curta demais: so exato
    assert not normalizar_cor("Blx", IP15).conhecida
    assert not normalizar_cor("Re", IP15).conhecida


@pytest.mark.parametrize("texto", ["", "   ", "não informada", "Não Informada"])
def test_cor_nao_informada_nao_e_cor_desconhecida(texto: str) -> None:
    r = normalizar_cor(texto, IP15)
    assert not r.informada
    assert not r.conhecida


def test_corrigida_marca_so_quando_o_nome_muda() -> None:
    assert normalizar_cor("Deserte Titanium", IP16_PRO).corrigida
    assert not normalizar_cor("Desert Titanium", IP16_PRO).corrigida


@given(st.text(max_size=40))
def test_normalizar_e_idempotente(texto: str) -> None:
    uma = normalizar_cor(texto, IP15)
    duas = normalizar_cor(uma.nome, IP15)
    assert duas.nome == uma.nome
    assert duas.conhecida == uma.conhecida or not uma.informada


# --- escassez verdadeira -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("quantidade", "esperado"),
    [(0, False), (1, True), (2, True), (3, False), (10, False)],
)
def test_ultimas_unidades_so_ate_o_limite(quantidade: int, esperado: bool) -> None:
    assert ULTIMAS_UNIDADES_MAX == 2
    assert ultimas_unidades(quantidade) is esperado


# --- faixa e marca -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("nome", "marca", "faixa"),
    [
        ("iPhone 16 Pro Max", "Apple", Faixa.TOPO),
        ("iPhone 15 Pro", "Apple", Faixa.TOPO),
        ("iPhone 16", "Apple", Faixa.INTERMEDIARIO),
        ("iPhone 15 Plus", "Apple", Faixa.INTERMEDIARIO),
        ("iPhone 11", "Apple", Faixa.ENTRADA),
        ("iPhone SE (2ª ou 3ª geração)", "Apple", Faixa.ENTRADA),
        ("Galaxy S24 Ultra", "Samsung", Faixa.TOPO),
        ("Samsung S24 Ultra", "Samsung", Faixa.TOPO),
        ("Galaxy S23", "Samsung", Faixa.INTERMEDIARIO),
        ("Galaxy A07 4G", "Samsung", Faixa.ENTRADA),
        ("Moto G54", "Motorola", Faixa.ENTRADA),
    ],
)
def test_faixa_do_modelo(nome: str, marca: str, faixa: Faixa) -> None:
    assert faixa_do_modelo(ModeloAparelho.de(nome, marca)) is faixa


def test_inferir_marca() -> None:
    assert inferir_marca("tem Samsung S24 Ultra?") == "Samsung"
    assert inferir_marca("galaxy s23") == "Samsung"
    assert inferir_marca("iphone 15") == "Apple"
    assert inferir_marca("Redmi Note 13") == "Xiaomi"
    assert inferir_marca("Moto G54") == "Motorola"
    assert inferir_marca("coisa qualquer") is None


# --- equivalentes ------------------------------------------------------------------------------


def _item(modelo: str, *, marca: str = "Apple", qtd: int = 2, gb: int = 256) -> ItemEstoque:
    m = ModeloAparelho.de(modelo, marca)
    return ItemEstoque(
        sku=f"{m.nome}-{gb}-{qtd}",
        modelo=m,
        capacidade=Capacidade(gb),
        cor="Black",
        condicao=Condicao.NOVO,
        preco_pix=Dinheiro(Decimal(5000)),
        quantidade=qtd,
    )


LOJA_IPHONE = [
    _item("iPhone 16 Pro Max"),
    _item("iPhone 16 Pro", gb=128),
    _item("iPhone 16 Pro", gb=256),  # mesmo modelo: so um entra
    _item("iPhone 15 Pro"),
    _item("iPhone 16"),
    _item("iPhone 15"),
    _item("iPhone 11"),
]


def test_samsung_topo_de_linha_numa_loja_so_de_iphone_traz_pro_e_pro_max() -> None:
    pedido = ModeloAparelho.de("Samsung S24 Ultra", "Samsung")
    achados = equivalentes(pedido, LOJA_IPHONE)
    nomes = [i.modelo.nome for i in achados]
    assert nomes == ["iPhone 16 Pro", "iPhone 16 Pro Max", "iPhone 15 Pro"] or (
        set(nomes) <= {"iPhone 16 Pro Max", "iPhone 16 Pro", "iPhone 15 Pro"} and len(nomes) == 3
    )
    assert len({n for n in nomes}) == len(nomes)  # um item por modelo


def test_no_maximo_tres_equivalentes() -> None:
    pedido = ModeloAparelho.de("Samsung S24 Ultra", "Samsung")
    assert len(equivalentes(pedido, LOJA_IPHONE)) <= 3
    assert len(equivalentes(pedido, LOJA_IPHONE, limite=1)) == 1


def test_intermediario_de_outra_marca_traz_a_linha_base() -> None:
    pedido = ModeloAparelho.de("Galaxy S23", "Samsung")
    nomes = {i.modelo.nome for i in equivalentes(pedido, LOJA_IPHONE)}
    assert nomes == {"iPhone 16", "iPhone 15"}


def test_entrada_de_outra_marca_traz_modelo_anterior() -> None:
    pedido = ModeloAparelho.de("Galaxy A07 4G", "Samsung")
    nomes = [i.modelo.nome for i in equivalentes(pedido, LOJA_IPHONE)]
    assert nomes == ["iPhone 11"]


def test_mesmo_fabricante_traz_o_mais_proximo_na_linha() -> None:
    loja = [_item("iPhone 14"), _item("iPhone 15 Pro"), _item("iPhone 16 Pro"), _item("iPhone 11")]
    pedido = ModeloAparelho.de("iPhone 17 Pro")  # lancamento que a loja nao tem
    nomes = [i.modelo.nome for i in equivalentes(pedido, loja)]
    assert nomes[0] == "iPhone 16 Pro"
    assert nomes[1] == "iPhone 15 Pro"


def test_equivalentes_ignora_esgotado_e_o_proprio_modelo() -> None:
    loja = [_item("iPhone 16 Pro", qtd=0), _item("iPhone 16"), _item("iPhone 17 Pro")]
    pedido = ModeloAparelho.de("iPhone 17 Pro")
    nomes = [i.modelo.nome for i in equivalentes(pedido, loja)]
    assert "iPhone 16 Pro" not in nomes
    assert "iPhone 17 Pro" not in nomes
    assert nomes == ["iPhone 16"]


def test_loja_sem_estoque_nao_tem_equivalente() -> None:
    assert equivalentes(ModeloAparelho.de("Samsung S24 Ultra", "Samsung"), []) == []
