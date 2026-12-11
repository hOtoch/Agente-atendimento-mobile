"""Preco do aparelho em ate 2 mensagens: `pede_preco` e `liberar_preco_aparelho` (dominio puro)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.domain.estoque import Condicao, ItemEstoque
from app.domain.preco_aparelho import (
    PEDIDOS_PARA_LIBERAR,
    DecisaoPreco,
    DoisPrecos,
    FaltaDado,
    PedirCor,
    PrecoExato,
    decidir_preco,
    liberar_preco_aparelho,
    pede_preco,
)
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho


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


# --- decidir_preco (spec 023): trava em capacidade, data, condicao e cor ----------------------


def _item(
    sku: str,
    *,
    cor: str | None = "Preto",
    gb: int = 128,
    preco: int = 4800,
    condicao: Condicao = Condicao.NOVO,
) -> ItemEstoque:
    return ItemEstoque(
        sku=sku,
        modelo=ModeloAparelho.de("iPhone 16"),
        capacidade=Capacidade(gb),
        cor=cor,
        condicao=condicao,
        preco_pix=Dinheiro(Decimal(preco)),
        quantidade=2,
        bateria_pct=80 if condicao is Condicao.SEMINOVO else None,
    )


def _decidir(itens: list[ItemEstoque], **kw: Any) -> DecisaoPreco:
    base: dict[str, Any] = {
        "capacidade": Capacidade(128),
        "condicao": Condicao.NOVO,
        "cor": None,
        "data_respondida": True,
        "cor_sem_preferencia": False,
        "vezes_cor_pedida": 0,
    }
    return decidir_preco(itens, **{**base, **kw})


def test_sem_data_nunca_libera() -> None:
    """Trava total na data (decisao do dono, 2026-12-10): vale em qualquer pedido, mesmo com cor."""
    itens = [_item("a", cor="Preto"), _item("b", cor="Azul")]
    assert _decidir(itens, data_respondida=False) == FaltaDado("data")
    assert _decidir(itens, data_respondida=False, cor="Preto", vezes_cor_pedida=5) == FaltaDado(
        "data"
    )
    assert _decidir(itens, data_respondida=False, condicao=None) == FaltaDado("data")


def test_sem_capacidade_pede_capacidade() -> None:
    """Mais de uma capacidade e nenhuma dita: a capacidade vem antes da data."""
    itens = [_item("a", gb=128), _item("b", gb=256, preco=5400)]
    assert _decidir(itens, capacidade=None, data_respondida=False) == FaltaDado("capacidade")
    assert _decidir(itens, capacidade=None) == FaltaDado("capacidade")


def test_capacidade_unica_nao_precisa_ser_dita() -> None:
    itens = [_item("a", gb=128)]
    assert isinstance(_decidir(itens, capacidade=None), PrecoExato)


def test_dois_precos_novo_primeiro() -> None:
    itens = [
        _item("n1", cor="Preto", preco=4800),
        _item("n2", cor="Azul", preco=4900),
        _item("s1", cor="Preto", preco=3900, condicao=Condicao.SEMINOVO),
        _item("s2", cor="Rosa", preco=3700, condicao=Condicao.SEMINOVO),
    ]
    decisao = _decidir(itens, condicao=None)
    assert isinstance(decisao, DoisPrecos)
    assert decisao.novo.sku == "n2"  # cor mais cara do novo
    assert decisao.seminovo.sku == "s1"  # idem do seminovo


def test_so_uma_condicao_existente_segue_o_fluxo_normal() -> None:
    itens = [_item("n1", preco=4800)]
    decisao = _decidir(itens, condicao=None)
    assert isinstance(decisao, PrecoExato)
    assert decisao.item.sku == "n1"


def test_cores_mesmo_preco_libera() -> None:
    """Rodada 4 (2026-12-09): a IA disse "o valor depende da cor" com as duas cores no mesmo
    preco. Cores no mesmo preco: o valor sai sem perguntar a cor."""
    itens = [_item("a", cor="Preto", preco=4800), _item("b", cor="Azul", preco=4800)]
    decisao = _decidir(itens)
    assert isinstance(decisao, PrecoExato)
    assert decisao.cor_assumida is False
    assert decisao.item.preco_pix.valor == Decimal(4800)


def test_cor_unica_libera() -> None:
    decisao = _decidir([_item("a", cor="Preto")])
    assert decisao == PrecoExato(_item("a", cor="Preto"), cor_assumida=False)


def test_cor_nao_informada_pelo_erp_nao_conta_como_cor_diferente() -> None:
    itens = [_item("a", cor=None, preco=4800), _item("b", cor="Preto", preco=4800)]
    decisao = _decidir(itens)
    assert isinstance(decisao, PrecoExato)
    assert decisao.cor_assumida is False


def test_mesma_cor_em_dois_idiomas_conta_uma_so() -> None:
    itens = [_item("a", cor="Black", preco=4800), _item("b", cor="Preto", preco=4800)]
    assert isinstance(_decidir(itens), PrecoExato)


def test_cores_precos_diferentes_pede_cor() -> None:
    itens = [
        _item("a", cor="Preto", preco=4800),
        _item("b", cor="Azul", preco=4900),
        _item("c", cor="Preto", preco=4800),
    ]
    decisao = _decidir(itens)
    assert isinstance(decisao, PedirCor)
    assert decisao.insistencia is False
    assert sorted(decisao.cores) == ["Azul", "Preto"]


def test_pedir_cor_mesmo_com_tanto_faz_na_primeira_vez() -> None:
    itens = [_item("a", cor="Preto", preco=4800), _item("b", cor="Azul", preco=4900)]
    decisao = _decidir(itens, cor_sem_preferencia=True, vezes_cor_pedida=0)
    assert isinstance(decisao, PedirCor)
    assert decisao.insistencia is False


def test_insiste_uma_vez() -> None:
    itens = [_item("a", cor="Preto", preco=4800), _item("b", cor="Azul", preco=4900)]
    decisao = _decidir(itens, vezes_cor_pedida=1)
    assert isinstance(decisao, PedirCor)
    assert decisao.insistencia is True


def test_tanto_faz_apos_insistir_mais_cara() -> None:
    itens = [_item("a", cor="Preto", preco=4800), _item("b", cor="Azul", preco=4900)]
    por_tanto_faz = _decidir(itens, cor_sem_preferencia=True, vezes_cor_pedida=1)
    por_insistencia = _decidir(itens, vezes_cor_pedida=2)
    for decisao in (por_tanto_faz, por_insistencia):
        assert isinstance(decisao, PrecoExato)
        assert decisao.item.sku == "b"
        assert decisao.cor_assumida is True


def test_cor_escolhida_vale_o_preco_daquela_cor() -> None:
    itens = [_item("a", cor="Preto", preco=4800), _item("b", cor="Azul", preco=4900)]
    decisao = _decidir(itens, cor="preto")
    assert isinstance(decisao, PrecoExato)
    assert decisao.item.sku == "a"
    assert decisao.cor_assumida is False


def test_cor_escolhida_em_outro_idioma() -> None:
    itens = [_item("a", cor="Preto", preco=4800), _item("b", cor="Azul", preco=4900)]
    decisao = _decidir(itens, cor="Black")
    assert isinstance(decisao, PrecoExato)
    assert decisao.item.sku == "a"


def test_cores_so_contam_na_condicao_do_cliente() -> None:
    """Novo tem cores no mesmo preco; o seminovo tem precos diferentes e nao entra na conta."""
    itens = [
        _item("n1", cor="Preto", preco=4800),
        _item("n2", cor="Azul", preco=4800),
        _item("s1", cor="Preto", preco=3900, condicao=Condicao.SEMINOVO),
        _item("s2", cor="Azul", preco=3700, condicao=Condicao.SEMINOVO),
    ]
    assert isinstance(_decidir(itens, condicao=Condicao.NOVO), PrecoExato)
    assert isinstance(_decidir(itens, condicao=Condicao.SEMINOVO), PedirCor)


def test_cores_so_contam_na_capacidade_do_cliente() -> None:
    itens = [
        _item("a", cor="Preto", gb=128, preco=4800),
        _item("b", cor="Azul", gb=128, preco=4800),
        _item("c", cor="Azul", gb=256, preco=5400),
    ]
    assert isinstance(_decidir(itens, capacidade=Capacidade(128)), PrecoExato)
