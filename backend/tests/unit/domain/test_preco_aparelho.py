"""Preco do aparelho: `pede_preco` e `decidir_preco` (dominio puro; spec 023)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.domain.estoque import Condicao, ItemEstoque
from app.domain.preco_aparelho import (
    DecisaoPreco,
    DoisPrecos,
    FaltaDado,
    PedirCor,
    PrecoExato,
    decidir_preco,
    pede_preco,
    pergunta_valor_troca,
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


def test_perguntar_cor_com_preco_igual() -> None:
    """M39 (2026-12-11): com o mesmo preco entre as cores o valor sai, mas a cor nunca era
    perguntada. Agora a decisao leva as cores a perguntar (a pergunta da mensagem e a cor)."""
    itens = [
        _item("a", cor="Preto", preco=4800),
        _item("b", cor="Azul", preco=4800),
        _item("c", cor="Branco", preco=4800),
    ]
    decisao = _decidir(itens)
    assert isinstance(decisao, PrecoExato)
    assert decisao.cor_assumida is False
    assert sorted(decisao.perguntar_cor) == ["Azul", "Branco", "Preto"]


def test_cor_dita_nao_pergunta() -> None:
    itens = [_item("a", cor="Preto", preco=4800), _item("b", cor="Azul", preco=4800)]
    decisao = _decidir(itens, cor="preto")
    assert isinstance(decisao, PrecoExato)
    assert decisao.perguntar_cor == ()


def test_tanto_faz_nao_pergunta_a_cor() -> None:
    itens = [_item("a", cor="Preto", preco=4800), _item("b", cor="Azul", preco=4800)]
    decisao = _decidir(itens, cor_sem_preferencia=True)
    assert isinstance(decisao, PrecoExato)
    assert decisao.perguntar_cor == ()


def test_cor_unica_ou_sem_cor_do_erp_nao_pergunta() -> None:
    unica = _decidir([_item("a", cor="Preto", preco=4800)])
    sem_cor = _decidir([_item("a", cor=None, preco=4800), _item("b", cor="Preto", preco=4800)])
    for decisao in (unica, sem_cor):
        assert isinstance(decisao, PrecoExato)
        assert decisao.perguntar_cor == ()


def test_precos_diferentes_continuam_pedindo_a_cor_antes_do_valor() -> None:
    itens = [_item("a", cor="Preto", preco=4000), _item("b", cor="Azul", preco=4200)]
    assert isinstance(_decidir(itens), PedirCor)
    terceira = _decidir(itens, vezes_cor_pedida=2)
    assert isinstance(terceira, PrecoExato)
    assert terceira.item.preco_pix.valor == Decimal(4200)
    assert terceira.cor_assumida is True
    assert terceira.perguntar_cor == ()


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


@pytest.mark.parametrize(
    "texto",
    [
        "quanto vale o meu iPhone 12?",
        "Quanto vale meu aparelho?",
        "quanto vale a minha troca",
        "qual o valor do meu usado?",
        "e quanto vocês dão no meu 12?",
        "quanto voces pagam no meu celular",
        "quanto vale a troca?",
    ],
)
def test_pergunta_valor_troca_reconhece_o_cliente_perguntando_quanto_vale_o_usado(
    texto: str,
) -> None:
    """Spec 028: com a opcao da loja desmarcada, so esta pergunta libera o valor do usado."""
    assert pergunta_valor_troca(texto) is True


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "quanto custa o iPhone 15?",
        "quanto fica no pix?",
        "tenho um iPhone 12 128GB para dar na troca",
        "pra quando eu compro? semana que vem",
        "a bateria está em 90%",
    ],
)
def test_pergunta_valor_troca_ignora_o_resto(texto: str) -> None:
    assert pergunta_valor_troca(texto) is False
