"""Recomendacao consultiva (#109): orcamento em pt-BR, principal, upsell e candidato de upgrade."""

from __future__ import annotations

from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.domain.estoque import Condicao, ItemEstoque
from app.domain.recomendacao import (
    UPSELL_MAX_PCT,
    Uso,
    candidato_de_upgrade,
    formatar_orcamento,
    parse_orcamento,
    recomendar,
    sem_limite,
    usos_de,
)
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

NOVO = Condicao.NOVO
SEMI = Condicao.SEMINOVO


def _i(
    sku: str,
    modelo: str,
    gb: int,
    preco: int | str,
    condicao: Condicao = NOVO,
    qtd: int = 2,
    cor: str | None = "Preto",
    marca: str = "Apple",
) -> ItemEstoque:
    return ItemEstoque(
        sku=sku,
        modelo=ModeloAparelho.de(modelo, marca),
        capacidade=Capacidade(gb),
        cor=cor,
        condicao=condicao,
        preco_pix=Dinheiro.de(preco),
        quantidade=qtd,
        bateria_pct=88 if condicao is SEMI else None,
    )


def _din(valor: int | str) -> Dinheiro:
    return Dinheiro.de(valor)


# Estoque parecido com o da loja demo: o que cabe em R$ 2.500 sao o 12 e o 13.
ESTOQUE = [
    _i("IP12-128", "iPhone 12", 128, 1999, SEMI),
    _i("IP13-128-AZUL", "iPhone 13", 128, 2399, SEMI, cor="Azul"),
    _i("IP13-128-PRETO", "iPhone 13", 128, 2499, SEMI),
    _i("IP13-256", "iPhone 13", 256, 2799, SEMI),
    _i("IP14-128", "iPhone 14", 128, 2999, SEMI),
    _i("IP15-128", "iPhone 15", 128, 4199),
]


# --- parse do orcamento ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("até R$ 2.500", "2500"),
        ("até 2.500", "2500"),
        ("R$ 2500", "2500"),
        ("2500", "2500"),
        ("2,5 mil", "2500"),
        ("2.5 mil", "2500"),
        ("3 mil", "3000"),
        ("3k", "3000"),
        ("uns R$ 2.500,00", "2500.00"),
        ("no máximo 1.999,90 reais", "1999.90"),
        ("R$2.500", "2500"),
        ("  até 4 mil  ", "4000"),
    ],
)
def test_parse_orcamento_ptbr(texto: str, esperado: str) -> None:
    assert parse_orcamento(texto) == Dinheiro(Decimal(esperado))


@pytest.mark.parametrize("texto", ["", "   ", "barato", "dois mil", "0", "R$ 5", "-300"])
def test_parse_orcamento_invalido(texto: str) -> None:
    with pytest.raises(ValueError):
        parse_orcamento(texto)


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [("sem limite", True), ("Sem teto", True), ("não tem limite", True), ("até 2.500", False)],
)
def test_sem_limite(texto: str, esperado: bool) -> None:
    assert sem_limite(texto) is esperado


def test_formatar_orcamento_como_o_cliente_fala() -> None:
    assert formatar_orcamento(Dinheiro(Decimal(2500))) == "R$ 2.500"
    assert formatar_orcamento(Dinheiro(Decimal("2499.90"))) == "R$ 2.499,90"


# --- uso ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("fotos", {Uso.FOTOS}),
        ("tirar foto e gravar vídeo", {Uso.FOTOS}),
        ("câmera boa", {Uso.FOTOS}),
        ("jogar Free Fire", {Uso.JOGOS}),
        ("jogos", {Uso.JOGOS}),
        ("trabalho", {Uso.TRABALHO}),
        ("presente para a filha", {Uso.PRESENTE}),
        ("fotos; é presente para a filha de 15 anos", {Uso.FOTOS, Uso.PRESENTE}),
        ("uso do dia a dia", set()),
        (None, set()),
        ("", set()),
    ],
)
def test_usos_de(texto: str | None, esperado: set[Uso]) -> None:
    assert usos_de(texto) == esperado


# --- principal ---------------------------------------------------------------------------------


def test_fotos_recomenda_o_modelo_mais_novo_dentro_do_teto_e_com_128gb() -> None:
    r = recomendar(ESTOQUE, _din(2500), "fotos")
    assert r is not None
    assert r.principal.sku == "IP13-128-AZUL"  # o 14 passa do teto; entre os 13 o mais barato
    assert not r.acima_do_orcamento
    assert r.motivo and "128GB" in r.motivo


def test_fotos_ignora_capacidade_abaixo_de_128gb() -> None:
    itens = [_i("IP13-64", "iPhone 13", 64, 1900, SEMI), ESTOQUE[0]]
    r = recomendar(itens, _din(2500), "fotos")
    assert r is not None
    assert r.principal.sku == "IP12-128"


def test_fotos_so_com_menos_de_128gb_nao_deixa_o_cliente_sem_opcao() -> None:
    itens = [_i("IP13-64", "iPhone 13", 64, 1900, SEMI)]
    r = recomendar(itens, _din(2500), "fotos")
    assert r is not None and r.principal.sku == "IP13-64"


def test_presente_prefere_novo_quando_couber() -> None:
    itens = [
        _i("IP12-NOVO", "iPhone 12", 128, 2300),
        _i("IP13-SEMI", "iPhone 13", 128, 2200, SEMI),
    ]
    r = recomendar(itens, _din(2500), "presente para a minha filha")
    assert r is not None and r.principal.sku == "IP12-NOVO"


def test_presente_sem_novo_dentro_do_teto_fica_com_o_seminovo() -> None:
    r = recomendar(ESTOQUE, _din(2500), "presente")
    assert r is not None and r.principal.condicao is SEMI


def test_sem_uso_recomenda_o_mais_novo_dentro_do_teto() -> None:
    r = recomendar(ESTOQUE, _din(3000), None)
    assert r is not None and r.principal.sku == "IP14-128"


def test_dentro_do_mesmo_modelo_prefere_novo_e_depois_o_mais_barato() -> None:
    itens = [
        _i("IP15-SEMI", "iPhone 15", 128, 3900, SEMI),
        _i("IP15-NOVO", "iPhone 15", 128, 4199),
        _i("IP15-NOVO-256", "iPhone 15", 256, 4699),
    ]
    r = recomendar(itens, _din(5000), None)
    assert r is not None and r.principal.sku == "IP15-NOVO"


def test_condicao_pedida_filtra_o_principal_e_o_upsell() -> None:
    itens = [*ESTOQUE, _i("IP13-NOVO", "iPhone 13", 128, 3100)]
    r = recomendar(itens, _din(3200), "fotos", Condicao.SEMINOVO)
    assert r is not None
    assert r.principal.condicao is SEMI
    assert r.upsell is None or r.upsell.item.condicao is SEMI


def test_orcamento_vale_no_limite_exato_e_nunca_e_estourado() -> None:
    r = recomendar(ESTOQUE, _din(2399), None)
    assert r is not None and r.principal.sku == "IP13-128-AZUL"  # 2399 cabe em 2399
    r = recomendar(ESTOQUE, _din("2398.99"), None)
    assert r is not None and r.principal.sku == "IP12-128"


def test_so_itens_com_estoque_entram() -> None:
    itens = [_i("IP13-ZERO", "iPhone 13", 128, 2000, SEMI, qtd=0), ESTOQUE[0]]
    r = recomendar(itens, _din(2500), None)
    assert r is not None and r.principal.sku == "IP12-128"


def test_sem_estoque_nenhum_nao_recomenda() -> None:
    assert recomendar([], _din(2500), "fotos") is None
    assert recomendar([_i("X", "iPhone 13", 128, 2000, qtd=0)], _din(2500), None) is None


def test_nada_dentro_do_orcamento_devolve_o_mais_barato_acima_com_aviso() -> None:
    itens = [_i("IP15-128", "iPhone 15", 128, 4199), _i("IP16-128", "iPhone 16", 128, 4830)]
    r = recomendar(itens, _din(2500), "fotos")
    assert r is not None
    assert r.acima_do_orcamento
    assert r.principal.sku == "IP15-128"
    assert r.upsell is None  # ja esta acima do teto: sem degrau acima


def test_marca_sem_ordem_de_lancamento_usa_o_maior_preco_dentro_do_teto() -> None:
    itens = [
        _i("S-A", "Galaxy A15", 128, 1200, marca="Samsung"),
        _i("S-B", "Galaxy A35", 128, 1800, marca="Samsung"),
        _i("S-C", "Galaxy S24", 256, 4500, marca="Samsung"),
    ]
    r = recomendar(itens, _din(2000), None)
    assert r is not None and r.principal.sku == "S-B"


# --- upsell ------------------------------------------------------------------------------------


def test_upsell_e_a_proxima_capacidade_com_o_motivo_ligado_ao_uso() -> None:
    r = recomendar(ESTOQUE, _din(2500), "fotos")
    assert r is not None and r.upsell is not None
    assert r.upsell.item.sku == "IP13-256"  # 2799 e 16,7% acima de 2399
    assert r.upsell.tipo == "capacidade"
    assert "256GB" in r.upsell.motivo and "dobro" in r.upsell.motivo and "foto" in r.upsell.motivo


def test_upsell_pode_passar_do_orcamento_mas_nao_de_25_por_cento_do_principal() -> None:
    r = recomendar(ESTOQUE, _din(2500), "fotos")
    assert r is not None and r.upsell is not None
    assert r.upsell.item.preco_pix > _din(2500)  # o upsell e a unica excecao ao teto
    assert r.upsell.item.preco_pix <= r.principal.preco_pix * (1 + UPSELL_MAX_PCT)


@pytest.mark.parametrize(("preco_acima", "tem"), [("2998.75", True), ("2998.76", False)])
def test_limite_de_25_por_cento_e_inclusivo(preco_acima: str, tem: bool) -> None:
    itens = [_i("BASE", "iPhone 13", 128, 2399), _i("TOPO", "iPhone 13", 256, preco_acima)]
    r = recomendar(itens, _din(2400), None)
    assert r is not None and r.principal.sku == "BASE"
    assert (r.upsell is not None) is tem


def test_sem_proxima_capacidade_o_upsell_e_o_modelo_logo_acima_na_linha() -> None:
    itens = [_i("BASE", "iPhone 13", 128, 2399), _i("PRO", "iPhone 13 Pro", 128, 2899)]
    r = recomendar(itens, _din(2500), "fotos")
    assert r is not None and r.upsell is not None
    assert r.upsell.item.sku == "PRO" and r.upsell.tipo == "modelo"
    assert "iPhone 13 Pro" in r.upsell.motivo


def test_modelo_acima_e_o_proximo_com_estoque_e_so_se_couber_nos_25_por_cento() -> None:
    itens = [
        _i("BASE", "iPhone 13", 128, 2000),
        _i("MINI-SEM-ESTOQUE", "iPhone 13 Pro", 128, 2200, qtd=0),
        _i("P14", "iPhone 14", 128, 2600),
        _i("P15", "iPhone 15", 128, 2300),
    ]
    r = recomendar(itens, _din(2100), None)
    assert r is not None and r.principal.sku == "BASE"
    # o 13 Pro esta esgotado: o proximo degrau com estoque e o 14 (30% acima: fora do limite)
    assert r.upsell is None


def test_capacidade_tem_prioridade_sobre_o_modelo_acima() -> None:
    itens = [
        _i("BASE", "iPhone 13", 128, 2399),
        _i("CAP", "iPhone 13", 256, 2799),
        _i("PRO", "iPhone 13 Pro", 128, 2599),
    ]
    r = recomendar(itens, _din(2500), None)
    assert r is not None and r.upsell is not None and r.upsell.item.sku == "CAP"


def test_capacidade_so_vale_para_a_mesma_condicao() -> None:
    itens = [_i("BASE", "iPhone 13", 128, 2399, SEMI), _i("NOVO-256", "iPhone 13", 256, 2799)]
    r = recomendar(itens, _din(2500), None)
    assert r is not None and r.principal.sku == "BASE"
    assert r.upsell is None


def test_upsell_precisa_de_estoque() -> None:
    itens = [_i("BASE", "iPhone 13", 128, 2399), _i("CAP", "iPhone 13", 256, 2799, qtd=0)]
    r = recomendar(itens, _din(2500), None)
    assert r is not None and r.upsell is None


def test_upsell_e_da_mesma_marca() -> None:
    itens = [
        _i("BASE", "iPhone 13", 128, 2399),
        _i("GAL", "Galaxy S23", 256, 2500, marca="Samsung"),
    ]
    r = recomendar(itens, _din(2400), None)
    assert r is not None and r.upsell is None


def test_marca_sem_linha_so_tem_degrau_de_capacidade() -> None:
    itens = [
        _i("A", "Galaxy A35", 128, 1800, marca="Samsung"),
        _i("B", "Galaxy A35", 256, 2000, marca="Samsung"),
        _i("C", "Galaxy S24", 128, 2100, marca="Samsung"),
    ]
    r = recomendar(itens, _din(1900), None)
    assert r is not None and r.principal.sku == "A"
    assert r.upsell is not None and r.upsell.item.sku == "B"


def test_motivo_do_upsell_muda_com_o_uso() -> None:
    itens = [_i("BASE", "iPhone 13", 128, 2399), _i("CAP", "iPhone 13", 256, 2799)]
    por_uso = {
        uso: recomendar(itens, _din(2500), uso)
        for uso in ("fotos", "jogos", "trabalho", "presente", None)
    }
    motivos = {u: r.upsell.motivo for u, r in por_uso.items() if r and r.upsell}
    assert len(motivos) == 5 and len(set(motivos.values())) == 5
    assert all("256GB" in m for m in motivos.values())


# --- candidato de upgrade (depois da ficha) --------------------------------------------------


def test_candidato_de_upgrade_e_o_degrau_acima_do_item_escolhido() -> None:
    atual = ESTOQUE[1]  # iPhone 13 128 seminovo, 2399
    c = candidato_de_upgrade(ESTOQUE, atual, "fotos", None)
    assert c is not None and c.item.sku == "IP13-256" and c.motivo


def test_candidato_de_upgrade_respeita_o_orcamento() -> None:
    atual = ESTOQUE[1]
    assert candidato_de_upgrade(ESTOQUE, atual, "fotos", _din(2500)) is None
    c = candidato_de_upgrade(ESTOQUE, atual, "fotos", _din(2799))
    assert c is not None and c.item.sku == "IP13-256"


def test_candidato_de_upgrade_sem_degrau_acima_devolve_none() -> None:
    topo = _i("TOPO", "iPhone 17 Pro Max", 1024, 9000)
    assert candidato_de_upgrade([topo], topo, None, None) is None


def test_candidato_de_upgrade_nunca_e_o_proprio_item_nem_mais_barato() -> None:
    atual = ESTOQUE[1]
    c = candidato_de_upgrade(ESTOQUE, atual, None, None)
    assert c is not None
    assert c.item.sku != atual.sku and c.item.preco_pix > atual.preco_pix


# --- propriedades (hypothesis) ----------------------------------------------------------------

_MODELOS = ["iPhone 12", "iPhone 13", "iPhone 13 Pro", "iPhone 14", "iPhone 15", "Galaxy S24"]


@st.composite
def _estoques(draw: st.DrawFn) -> list[ItemEstoque]:
    n = draw(st.integers(min_value=0, max_value=10))
    itens = []
    for k in range(n):
        modelo = draw(st.sampled_from(_MODELOS))
        marca = "Samsung" if modelo.startswith("Galaxy") else "Apple"
        itens.append(
            _i(
                f"SKU{k}",
                modelo,
                draw(st.sampled_from([64, 128, 256, 512])),
                draw(st.integers(min_value=800, max_value=9000)),
                draw(st.sampled_from([NOVO, SEMI])),
                draw(st.integers(min_value=0, max_value=3)),
                marca=marca,
            )
        )
    return itens


@settings(max_examples=150, deadline=None)
@given(
    itens=_estoques(),
    orcamento=st.integers(min_value=500, max_value=10000),
    uso=st.sampled_from([None, "fotos", "presente", "jogos", "trabalho", "fotos e presente"]),
    condicao=st.sampled_from([None, NOVO, SEMI]),
)
def test_propriedade_upsell_so_com_estoque_mesma_marca_ate_25_por_cento_e_com_motivo(
    itens: list[ItemEstoque], orcamento: int, uso: str | None, condicao: Condicao | None
) -> None:
    r = recomendar(itens, _din(orcamento), uso, condicao)
    disponiveis = [i for i in itens if i.disponivel and condicao in (None, i.condicao)]
    if not disponiveis:
        assert r is None
        return
    assert r is not None
    assert r.principal in disponiveis
    if r.acima_do_orcamento:
        assert all(i.preco_pix > _din(orcamento) for i in disponiveis)
        assert r.upsell is None
    else:
        assert r.principal.preco_pix <= _din(orcamento)
    if r.upsell is not None:
        item = r.upsell.item
        assert item.disponivel
        assert item.modelo.marca == r.principal.modelo.marca
        assert item.preco_pix > r.principal.preco_pix
        assert item.preco_pix <= r.principal.preco_pix * (1 + UPSELL_MAX_PCT)
        assert condicao in (None, item.condicao)
        assert r.upsell.motivo.strip()
