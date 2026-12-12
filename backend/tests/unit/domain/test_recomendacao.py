"""Recomendacao consultiva (#109): orcamento em pt-BR, principal, upsell e candidato de upgrade."""

from __future__ import annotations

from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.domain.estoque import Condicao, ItemEstoque
from app.domain.recomendacao import (
    ACIMA_DO_ORCAMENTO_MAX_PCT,
    MarcaAmbigua,
    Uso,
    aparelhos_do_cliente,
    candidato_de_upgrade,
    formatar_orcamento,
    marca_desejada,
    parse_orcamento,
    pede_barato,
    recomendar,
    sem_limite,
    sugestoes_de_entrada,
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


# --- principal: o mais proximo do orcamento -----------------------------------------------------


def test_principal_e_o_que_mais_se_aproxima_do_orcamento() -> None:
    r = recomendar(ESTOQUE, _din(2500), "fotos")
    assert r is not None
    assert r.principal.sku == "IP13-128-PRETO"  # R$ 2.499: o mais perto de R$ 2.500
    assert not r.acima_do_orcamento
    assert r.motivo and "128GB" in r.motivo


def test_presente_nao_desce_para_um_novo_bem_abaixo_do_orcamento() -> None:
    """Teste manual (2026-12-01): com R$ 3 mil para presente, a IA indicou um Xiaomi de R$ 1.900."""
    itens = [
        _i("XI", "Redmi 15C", 256, 1900, marca="Xiaomi"),
        _i("IP12", "iPhone 12", 128, 2399, SEMI),
        _i("IP13", "iPhone 13", 128, 2899, SEMI),
        _i("IP14", "iPhone 14", 128, 3299, SEMI),
    ]
    r = recomendar(itens, _din(3000), "presente para a minha namorada")
    assert r is not None
    assert r.principal.sku == "IP13"
    assert r.acima is not None and r.acima.item.sku == "IP14"
    assert r.abaixo is not None and r.abaixo.item.sku == "IP12"


def test_fotos_ignora_capacidade_abaixo_de_128gb() -> None:
    itens = [_i("IP13-64", "iPhone 13", 64, 1900, SEMI), ESTOQUE[0]]
    r = recomendar(itens, _din(2500), "fotos")
    assert r is not None
    assert r.principal.sku == "IP12-128"


def test_fotos_so_com_menos_de_128gb_nao_deixa_o_cliente_sem_opcao() -> None:
    itens = [_i("IP13-64", "iPhone 13", 64, 1900, SEMI)]
    r = recomendar(itens, _din(2500), "fotos")
    assert r is not None and r.principal.sku == "IP13-64"


def test_empate_de_preco_prefere_o_modelo_mais_novo_e_depois_o_novo() -> None:
    itens = [
        _i("IP13-NOVO", "iPhone 13", 128, 2999),
        _i("IP14-SEMI", "iPhone 14", 128, 2999, SEMI),
        _i("IP14-NOVO", "iPhone 14", 128, 2999),
    ]
    r = recomendar(itens, _din(3000), None)
    assert r is not None and r.principal.sku == "IP14-NOVO"


def test_condicao_pedida_filtra_as_tres_opcoes() -> None:
    itens = [*ESTOQUE, _i("IP13-NOVO", "iPhone 13", 128, 2450)]
    r = recomendar(itens, _din(2500), "fotos", Condicao.SEMINOVO)
    assert r is not None
    opcoes = [r.principal] + [a.item for a in (r.acima, r.abaixo) if a is not None]
    assert all(i.condicao is SEMI for i in opcoes)


def test_orcamento_vale_no_limite_exato_e_o_principal_nunca_o_estoura() -> None:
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
    assert r.acima is None and r.abaixo is None


# --- as duas alternativas: um pouco acima e um pouco abaixo -----------------------------------


def test_acima_e_abaixo_sao_os_vizinhos_de_preco_sem_repetir_o_aparelho() -> None:
    r = recomendar(ESTOQUE, _din(2500), "fotos")
    assert r is not None and r.acima is not None and r.abaixo is not None
    assert r.acima.item.sku == "IP13-256"  # R$ 2.799: a proxima opcao mais cara
    # o 13 128GB azul (R$ 2.399) e o mesmo aparelho do principal em outra cor: nao conta
    assert r.abaixo.item.sku == "IP12-128"
    assert r.acima.motivo.strip() and r.abaixo.motivo.strip()


@pytest.mark.parametrize(("preco_acima", "tem"), [("2300.00", True), ("2300.01", False)])
def test_acima_vai_ate_15_por_cento_alem_do_orcamento(preco_acima: str, tem: bool) -> None:
    itens = [_i("BASE", "iPhone 13", 128, 2000), _i("TOPO", "iPhone 13", 256, preco_acima)]
    r = recomendar(itens, _din(2000), None)
    assert r is not None and r.principal.sku == "BASE"
    assert (r.acima is not None) is tem


def test_acima_nao_e_outra_marca_nem_modelo_sem_degrau_real() -> None:
    itens = [
        _i("BASE", "iPhone 13", 128, 2400),
        _i("GAL", "Galaxy S23", 256, 2600, marca="Samsung"),
    ]
    r = recomendar(itens, _din(2500), None)
    assert r is not None and r.acima is None


def test_mais_caro_de_geracao_anterior_nao_e_acima() -> None:
    """PRD 011: no presente, o 13 Pro Max apareceu como "um passo acima" do iPhone 17."""
    itens = [
        _i("IP17", "iPhone 17", 128, 3900),
        _i("IP13PM", "iPhone 13 Pro Max", 256, 4400),
        _i("IP16", "iPhone 16", 128, 3500),
    ]
    r = recomendar(itens, _din(4000), "presente")
    assert r is not None and r.principal.sku == "IP17"
    assert r.acima is None
    assert r.abaixo is not None and r.abaixo.item.sku == "IP16"


def test_acima_e_a_proxima_capacidade_do_mesmo_aparelho_com_o_motivo_da_capacidade() -> None:
    itens = [
        _i("IP15-128", "iPhone 15", 128, 3800),
        _i("IP15-256", "iPhone 15", 256, 4200),
        _i("IP13PM", "iPhone 13 Pro Max", 256, 4300),
    ]
    r = recomendar(itens, _din(4000), None)
    assert r is not None and r.principal.sku == "IP15-128"
    assert r.acima is not None and r.acima.item.sku == "IP15-256"
    assert "256GB" in r.acima.motivo and "dobro" in r.acima.motivo


def test_acima_e_o_modelo_mais_novo_da_mesma_linha_com_o_motivo_do_modelo() -> None:
    itens = [_i("IP14", "iPhone 14", 128, 3800), _i("IP15", "iPhone 15", 128, 4100)]
    r = recomendar(itens, _din(4000), "fotos")
    assert r is not None and r.principal.sku == "IP14"
    assert r.acima is not None and r.acima.item.sku == "IP15"
    assert "iPhone 15" in r.acima.motivo and "logo acima" in r.acima.motivo


def test_entre_varios_degraus_o_acima_e_o_mais_barato() -> None:
    itens = [
        _i("IP14-128", "iPhone 14", 128, 3800),
        _i("IP14-256", "iPhone 14", 256, 4300),
        _i("IP14P", "iPhone 14 Plus", 128, 4100),
    ]
    r = recomendar(itens, _din(4000), None)
    assert r is not None and r.principal.sku == "IP14-128"
    assert r.acima is not None and r.acima.item.sku == "IP14P"


def test_degrau_real_acima_do_teto_nao_vira_acima() -> None:
    itens = [_i("IP15-128", "iPhone 15", 128, 3800), _i("IP15-256", "iPhone 15", 256, 4601)]
    r = recomendar(itens, _din(4000), None)
    assert r is not None and r.acima is None


def test_acima_so_olha_o_estoque_da_condicao_pedida() -> None:
    itens = [
        _i("SEMI", "iPhone 15", 128, 3800, SEMI),
        _i("NOVO-256", "iPhone 15", 256, 4200, NOVO),
    ]
    r = recomendar(itens, _din(4000), None, SEMI)
    assert r is not None and r.acima is None


def test_sem_vizinhos_fica_so_o_principal() -> None:
    r = recomendar([_i("SO", "iPhone 13", 128, 2400)], _din(2500), None)
    assert r is not None and r.acima is None and r.abaixo is None


def test_motivo_do_acima_na_proxima_capacidade_fala_do_espaco_ligado_ao_uso() -> None:
    itens = [_i("BASE", "iPhone 13", 128, 2399), _i("CAP", "iPhone 13", 256, 2799)]
    r = recomendar(itens, _din(2500), "fotos")
    assert r is not None and r.acima is not None
    assert "256GB" in r.acima.motivo and "dobro" in r.acima.motivo and "foto" in r.acima.motivo


# --- degrau acima (candidato_de_upgrade, depois da ficha) --------------------------------------

BASE_13 = _i("BASE", "iPhone 13", 128, 2399)


def test_upsell_e_a_proxima_capacidade_com_o_motivo_ligado_ao_uso() -> None:
    c = candidato_de_upgrade(ESTOQUE, ESTOQUE[1], "fotos", None)
    assert c is not None
    assert c.item.sku == "IP13-256"  # 2799 e 16,7% acima de 2399
    assert c.tipo == "capacidade"
    assert "256GB" in c.motivo and "dobro" in c.motivo and "foto" in c.motivo


@pytest.mark.parametrize(("preco_acima", "tem"), [("2998.75", True), ("2998.76", False)])
def test_limite_de_25_por_cento_e_inclusivo(preco_acima: str, tem: bool) -> None:
    itens = [BASE_13, _i("TOPO", "iPhone 13", 256, preco_acima)]
    assert (candidato_de_upgrade(itens, BASE_13, None, None) is not None) is tem


def test_sem_proxima_capacidade_o_upsell_e_o_modelo_logo_acima_na_linha() -> None:
    itens = [BASE_13, _i("PRO", "iPhone 13 Pro", 128, 2899)]
    c = candidato_de_upgrade(itens, BASE_13, "fotos", None)
    assert c is not None and c.item.sku == "PRO" and c.tipo == "modelo"
    assert "iPhone 13 Pro" in c.motivo


def test_capacidade_tem_prioridade_sobre_o_modelo_acima() -> None:
    itens = [BASE_13, _i("CAP", "iPhone 13", 256, 2799), _i("PRO", "iPhone 13 Pro", 128, 2599)]
    c = candidato_de_upgrade(itens, BASE_13, None, None)
    assert c is not None and c.item.sku == "CAP"


def test_capacidade_so_vale_para_a_mesma_condicao() -> None:
    base = _i("BASE", "iPhone 13", 128, 2399, SEMI)
    assert (
        candidato_de_upgrade([base, _i("N256", "iPhone 13", 256, 2799)], base, None, None) is None
    )


def test_upsell_precisa_de_estoque_e_da_mesma_marca() -> None:
    itens = [
        BASE_13,
        _i("CAP", "iPhone 13", 256, 2799, qtd=0),
        _i("GAL", "Galaxy S23", 256, 2500, marca="Samsung"),
    ]
    assert candidato_de_upgrade(itens, BASE_13, None, None) is None


def test_marca_sem_linha_so_tem_degrau_de_capacidade() -> None:
    a = _i("A", "Galaxy A35", 128, 1800, marca="Samsung")
    itens = [a, _i("B", "Galaxy A35", 256, 2000, marca="Samsung")]
    c = candidato_de_upgrade(itens, a, None, None)
    assert c is not None and c.item.sku == "B"


def test_motivo_do_upsell_muda_com_o_uso() -> None:
    itens = [BASE_13, _i("CAP", "iPhone 13", 256, 2799)]
    motivos = {
        uso: c.motivo
        for uso in ("fotos", "jogos", "trabalho", "presente", None)
        if (c := candidato_de_upgrade(itens, BASE_13, uso, None))
    }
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
def test_propriedade_tres_opcoes_com_estoque_e_nas_faixas_de_preco(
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
        assert r.acima is None and r.abaixo is None
        return
    assert r.principal.preco_pix <= _din(orcamento)
    teto = _din(orcamento) * (1 + ACIMA_DO_ORCAMENTO_MAX_PCT)
    if r.acima is not None:
        assert r.acima.item in disponiveis
        assert r.principal.preco_pix < r.acima.item.preco_pix <= teto
        assert r.acima.motivo.strip()
    if r.abaixo is not None:
        assert r.abaixo.item in disponiveis
        assert r.abaixo.item.preco_pix < r.principal.preco_pix
        assert r.abaixo.motivo.strip()


# --- marca pedida e "mais em conta" so a pedido (spec 024, rodada 4 de 2026-12-09) -------------

_MOTO = _i("MOTO-G34", "Moto G34", 128, 900, marca="Motorola")
_SAMSUNG = _i("SAM-A15", "Galaxy A15", 128, 1100, marca="Samsung")
_MIX = [
    _MOTO,
    _SAMSUNG,
    _i("IP12-128", "iPhone 12", 128, 1999, SEMI),
    _i("IP13-128", "iPhone 13", 128, 2499, SEMI),
    _i("IP13-256", "iPhone 13", 256, 2799, SEMI),
    _i("IP14-128", "iPhone 14", 128, 2999, SEMI),
    _i("IP15-128", "iPhone 15", 128, 4199),
]


@pytest.mark.parametrize(
    "texto",
    [
        "quero algo mais em conta",
        "tem algo barato?",
        "Algo baratinho",
        "quero um mais econômico",
        "não quero gastar muito",
        "quero gastar pouco",
        "algo mais acessível",
        "preço baixo",
    ],
)
def test_pede_barato_reconhece_o_pedido(texto: str) -> None:
    assert pede_barato(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "quero um iPhone bom",
        "tenho 3 mil para gastar",
        "quanto custa o 13?",
        "não quero um barato, quero qualidade",
        "",
    ],
)
def test_pede_barato_nao_dispara_sem_pedido(texto: str) -> None:
    assert not pede_barato(texto)


def test_marca_pedida_so_recomenda_a_marca() -> None:
    """Rodada 4 (2026-12-09): "um iPhone bom" recebeu um Moto G34 como alternativa."""
    r = recomendar(_MIX, _din(2500), None, marca="Apple")
    assert r is not None
    itens = [r.principal, *(a.item for a in (r.acima, r.abaixo) if a is not None)]
    assert itens and all(i.modelo.marca == "Apple" for i in itens)


def test_marca_pedida_vale_sem_diferenciar_maiusculas() -> None:
    r = recomendar(_MIX, _din(1000), None, marca="motorola")
    assert r is not None and r.principal.sku == "MOTO-G34"


def test_marca_sem_estoque_nao_recomenda_nada() -> None:
    assert recomendar(_MIX, _din(2500), None, marca="Xiaomi") is None


def test_marca_pedida_acima_do_orcamento_so_mostra_a_marca() -> None:
    r = recomendar(_MIX, _din(500), None, marca="Apple")
    assert r is not None and r.acima_do_orcamento and r.principal.sku == "IP12-128"


def test_sem_marca_nada_muda() -> None:
    assert recomendar(_MIX, _din(1000), None) == recomendar(_MIX, _din(1000), None, marca=None)


def test_sem_teto_e_pediu_barato_o_principal_e_o_mais_em_conta() -> None:
    r = recomendar(_MIX, None, None, marca="Apple", pediu_barato=True)
    assert r is not None and r.principal.sku == "IP12-128"
    r2 = recomendar(_MIX, None, None, marca="Apple")
    assert r2 is not None and r2.principal.sku == "IP15-128"  # sem pedido: segue o mais caro


def test_entrada_com_marca_so_traz_a_marca() -> None:
    itens = sugestoes_de_entrada(_MIX, None, marca="Apple", pediu_barato=True)
    assert [i.modelo.nome for i in itens] == ["iPhone 12", "iPhone 13", "iPhone 14"]


def test_entrada_pediu_barato_sem_marca_traz_os_mais_baratos_de_qualquer_marca() -> None:
    itens = sugestoes_de_entrada(_MIX, None, marca=None, pediu_barato=True)
    assert [i.sku for i in itens] == ["MOTO-G34", "SAM-A15", "IP12-128"]


def test_entrada_sem_pedido_de_barato_nao_oferece_os_mais_em_conta() -> None:
    """Sem falar de preco: os modelos mais novos da marca, nunca o Moto G34 do fim da fila."""
    itens = sugestoes_de_entrada(_MIX, None, marca="Apple", pediu_barato=False)
    assert [i.modelo.nome for i in itens] == ["iPhone 15", "iPhone 14", "iPhone 13"]
    sem_marca = sugestoes_de_entrada(_MIX, None, marca=None, pediu_barato=False)
    assert "MOTO-G34" not in {i.sku for i in sem_marca}


def test_entrada_respeita_a_condicao_e_marca_sem_estoque_vazia() -> None:
    novos = sugestoes_de_entrada(_MIX, Condicao.NOVO, marca="Apple", pediu_barato=True)
    assert [i.sku for i in novos] == ["IP15-128"]
    assert sugestoes_de_entrada(_MIX, None, marca="Xiaomi", pediu_barato=True) == []


@pytest.mark.parametrize(
    ("fala", "marca"),
    [
        ("quero um iPhone bom", "Apple"),
        ("tem Samsung?", "Samsung"),
        ("quero um moto g84", "Motorola"),
        ("tenho um Samsung A10 velho e quero um celular novo", None),
        ("trabalho de moto, quero um celular", None),
        ("quero gastar um poco menos", None),
        ("meu iphone 11 quebrou, quero um samsung", "Samsung"),
        ("tem um iphone 13?", "Apple"),
        ("tem um samsung bom até 2000?", "Samsung"),
        ("quero um iphone usado até 2.500", "Apple"),
        ("vocês têm iphone usado?", "Apple"),
        ("quero um samsung pro meu filho", "Samsung"),
        ("quero um iphone mais atual", "Apple"),
        ("quero dar um iphone de presente", "Apple"),
        ("quero trocar meu samsung por um iphone", "Apple"),
        ("tenho um samsung galaxy a10 e quero um celular", None),
        ("quero um poco x6", "Xiaomi"),
        ("tem moto g84?", "Motorola"),
        ("dou um iphone 11 na troca e quero um samsung", "Samsung"),
        ("na troca vai um iphone xr, quero samsung", "Samsung"),
        ("o iphone 12 fica na troca, quero um samsung", "Samsung"),
        ("quero um iphone de entrada", "Apple"),
        ("quero um samsung na troca do meu iphone", "Samsung"),
        ("quanto fica o samsung s23 na troca do meu iphone 11", "Samsung"),
        ("quero um iphone 13 na troca do meu samsung", "Apple"),
        ("aceita iphone na troca?", None),
        ("o iphone 12 vai na troca do samsung s23", "Samsung"),
        ("o iphone 11 entra na troca do samsung?", "Samsung"),
        ("iphone 11 fica na troca do samsung a54?", "Samsung"),
        ("dou meu samsung e quero outro samsung", "Samsung"),
    ],
)
def test_marca_desejada(fala: str, marca: str | None) -> None:
    """Revisao do PR #410: so a marca que o cliente quer comprar, nunca a do usado nem palavra
    solta."""
    assert marca_desejada(fala) == marca


@pytest.mark.parametrize(
    ("fala", "marca"),
    [
        ("quero um samsung na troca de um iphone", "Samsung"),
        ("meu celular é um iphone 11, quero um samsung", "Samsung"),
        ("eu uso iphone e quero um samsung", "Samsung"),
        ("quero samsung, meu aparelho atual é iphone", "Samsung"),
        ("tenho um iphone, quero um samsung na troca dele", "Samsung"),
        ("tenho um samsung, quero iphone", "Apple"),
        ("quero um iphone 15, dou meu samsung", "Apple"),
        ("tenho iPhone, quero ver Samsung também", "Samsung"),
    ],
)
def test_marca_desejada_casos_reais(fala: str, marca: str) -> None:
    """SCRUM-139 (antigas #418 e #424): a marca do aparelho que o cliente tem ou dá na troca
    ("uso iphone", "meu celular é um iphone 11", "na troca de um iphone") não é a pedida; antes
    o código pegava a primeira marca da lista fixa (Apple)."""
    assert marca_desejada(fala) == marca


@pytest.mark.parametrize(
    ("fala", "marcas"),
    [
        ("iphone ou samsung, qual vale mais a pena?", ("Apple", "Samsung")),
        ("samsung ou iphone, qual é melhor?", ("Samsung", "Apple")),
        ("quero um xiaomi, um samsung ou um iphone", ("Xiaomi", "Samsung", "Apple")),
    ],
)
def test_marca_ambigua(fala: str, marcas: tuple[str, ...]) -> None:
    """Duas marcas e nada que as separe: o código não escolhe, a IA pergunta qual o cliente quer
    (marcas na ordem em que ele as disse)."""
    achada = marca_desejada(fala)
    assert achada == MarcaAmbigua(marcas)


def test_marca_repetida_nao_e_ambigua() -> None:
    assert marca_desejada("quero um samsung, tipo um galaxy s23") == "Samsung"


@pytest.mark.parametrize(
    ("fala", "modelo"),
    [
        ("meu celular é um iphone 11, quero um samsung", "iphone 11"),
        ("eu uso iphone 11 pro max e quero um samsung", "iphone 11 pro max"),
        ("tenho um galaxy s23 ultra, quero iphone", "galaxy s23 ultra"),
        ("quero um samsung na troca de um iphone 12", "iphone 12"),
    ],
)
def test_aparelho_do_cliente_acha_o_modelo_que_ele_disse_ter(fala: str, modelo: str) -> None:
    assert modelo in aparelhos_do_cliente(fala)


@pytest.mark.parametrize(
    "fala",
    ["tenho um iphone, quero um iphone 15", "quero um iphone 15", "uso iphone e quero samsung"],
)
def test_aparelho_do_cliente_so_marca_nao_e_modelo(fala: str) -> None:
    assert not any(any(c.isdigit() for c in a) for a in aparelhos_do_cliente(fala))
