"""Sem preferencia (#106): resolvedor puro, deteccao do "tanto faz" e a ficha com o campo tipado."""

from __future__ import annotations

from decimal import Decimal

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.domain.estoque import Condicao, ItemEstoque
from app.domain.ficha import Ficha, Pendencia, pendencias
from app.domain.preferencia import (
    CampoPreferencia,
    campo_de,
    resolver_sem_preferencia,
    sem_preferencia_em,
)
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

COR = CampoPreferencia.COR
CAP = CampoPreferencia.CAPACIDADE
BAT = CampoPreferencia.BATERIA


def _item(
    sku: str,
    cor: str | None = "Preto",
    gb: int = 128,
    preco: int = 4800,
    qtd: int = 2,
    condicao: Condicao = Condicao.NOVO,
    bateria: int | None = None,
) -> ItemEstoque:
    return ItemEstoque(
        sku=sku,
        modelo=ModeloAparelho.de("iPhone 16"),
        capacidade=Capacidade(gb),
        cor=cor,
        condicao=condicao,
        preco_pix=Dinheiro(Decimal(preco)),
        quantidade=qtd,
        bateria_pct=bateria,
    )


# --- resolvedor: a tabela do criterio ------------------------------------------------------


def test_cor_vai_para_a_de_maior_quantidade_em_estoque() -> None:
    itens = [_item("P", "Preto", qtd=2), _item("B", "Branco", qtd=7), _item("R", "Rosa", qtd=3)]
    assert resolver_sem_preferencia(itens, {COR}) == itens[1]


def test_cor_soma_as_unidades_da_mesma_cor_entre_condicoes() -> None:
    itens = [
        _item("B", "Branco", qtd=4),
        _item("P1", "Preto", qtd=3),
        _item("P2", "Preto", qtd=3, condicao=Condicao.SEMINOVO, bateria=90),
    ]
    assert resolver_sem_preferencia(itens, {COR}) == [itens[1], itens[2]]


def test_cor_empate_desempata_por_nome_de_forma_estavel() -> None:
    itens = [_item("R", "Rosa", qtd=3), _item("A", "Azul", qtd=3), _item("P", "Preto", qtd=3)]
    assert resolver_sem_preferencia(itens, {COR}) == itens[1]
    assert resolver_sem_preferencia(list(reversed(itens)), {COR}) == itens[1]


def test_cor_ignora_idioma_na_hora_de_somar() -> None:
    itens = [_item("P", "Preto", qtd=2), _item("K", "Black", qtd=2), _item("B", "Branco", qtd=3)]
    assert resolver_sem_preferencia(itens, {COR}) == [itens[0], itens[1]]


def test_bateria_vai_para_o_seminovo_de_maior_bateria() -> None:
    itens = [
        _item("A", condicao=Condicao.SEMINOVO, bateria=85),
        _item("B", condicao=Condicao.SEMINOVO, bateria=93),
        _item("C", condicao=Condicao.SEMINOVO, bateria=88),
    ]
    assert resolver_sem_preferencia(itens, {BAT}) == itens[1]


def test_bateria_mantem_o_novo_e_descarta_seminovo_sem_dado_quando_ha_dado() -> None:
    novo = _item("N")
    com_dado = _item("C", condicao=Condicao.SEMINOVO, bateria=90)
    sem_dado = _item("S", condicao=Condicao.SEMINOVO, bateria=None)
    assert resolver_sem_preferencia([novo, sem_dado, com_dado], {BAT}) == [novo, com_dado]


def test_bateria_sem_nenhum_dado_nao_descarta_ninguem() -> None:
    itens = [
        _item("S1", condicao=Condicao.SEMINOVO, bateria=None),
        _item("S2", condicao=Condicao.SEMINOVO, bateria=None),
    ]
    assert resolver_sem_preferencia(itens, {BAT}) == itens


def test_armazenamento_vai_para_a_capacidade_do_menor_preco() -> None:
    itens = [
        _item("G256", gb=256, preco=5400),
        _item("G128", gb=128, preco=4800),
        _item("G512", gb=512, preco=7200),
    ]
    assert resolver_sem_preferencia(itens, {CAP}) == itens[1]


def test_armazenamento_e_cor_juntos_primeiro_a_capacidade_depois_a_cor() -> None:
    itens = [
        _item("128-P", "Preto", gb=128, preco=4800, qtd=1),
        _item("128-B", "Branco", gb=128, preco=4800, qtd=4),
        _item("256-R", "Rosa", gb=256, preco=5400, qtd=9),
    ]
    assert resolver_sem_preferencia(itens, {CAP, COR}) == itens[1]


def test_sem_campos_devolve_os_itens_disponiveis() -> None:
    itens = [_item("A", qtd=2), _item("B", "Rosa", qtd=0)]
    assert resolver_sem_preferencia(itens, set()) == itens[0]


def test_sem_nenhum_disponivel_devolve_lista_vazia() -> None:
    assert resolver_sem_preferencia([_item("A", qtd=0)], {COR}) == []
    assert resolver_sem_preferencia([], {COR}) == []


def test_esgotado_nunca_e_escolhido() -> None:
    itens = [_item("P", "Preto", qtd=0), _item("B", "Branco", qtd=1)]
    assert resolver_sem_preferencia(itens, {COR}) == itens[1]


def test_orcamento_respeita_o_teto_quando_alguma_opcao_cabe() -> None:
    teto = Dinheiro(Decimal("5000"))
    itens = [
        _item("G128", gb=128, preco=4800, qtd=1),
        _item("G256", gb=256, preco=5400, qtd=9),
    ]
    assert resolver_sem_preferencia(itens, {COR}, teto) == itens[0]
    cores = [_item("A", "Azul", preco=6000, qtd=9), _item("B", "Rosa", preco=5000, qtd=1)]
    assert resolver_sem_preferencia(cores, {COR}, teto) == cores[1]


def test_orcamento_que_nada_cabe_nao_esvazia_o_resultado() -> None:
    itens = [_item("A", preco=6000)]
    assert resolver_sem_preferencia(itens, {COR}, Dinheiro(Decimal("1000"))) == itens[0]


_cores = st.sampled_from(["Preto", "Branco", "Rosa", "Azul", "Black", "Verde"])
_itens = st.lists(
    st.builds(
        _item,
        sku=st.uuids().map(str),
        cor=_cores,
        gb=st.sampled_from([64, 128, 256, 512]),
        preco=st.integers(min_value=500, max_value=12000),
        qtd=st.integers(min_value=0, max_value=9),
        condicao=st.just(Condicao.NOVO),
    ),
    max_size=8,
)
_campos = st.sets(st.sampled_from(list(CampoPreferencia)))


@settings(suppress_health_check=[HealthCheck.too_slow], deadline=None)
@given(_itens, _campos)
def test_o_escolhido_sempre_esta_em_estoque_e_vem_da_lista(
    itens: list[ItemEstoque], campos: set[CampoPreferencia]
) -> None:
    r = resolver_sem_preferencia(itens, campos)
    escolhidos = [r] if isinstance(r, ItemEstoque) else r
    assert all(i.quantidade > 0 and i in itens for i in escolhidos)
    assert bool(escolhidos) == any(i.quantidade > 0 for i in itens)


# --- sem_preferencia_em --------------------------------------------------------------------


@pytest.mark.parametrize(
    "texto",
    [
        "tanto faz",
        "Tanto faz!",
        "tanto faz a cor",
        "a cor tanto faz",
        "qualquer uma",
        "qualquer uma serve",
        "qualquer cor",
        "não importa",
        "nao importa a cor",
        "pode ser qualquer uma",
        "pode ser qualquer",
        "tanto faz, o que você tiver",
    ],
)
def test_sem_preferencia_em_casos_positivos_para_a_cor(texto: str) -> None:
    assert sem_preferencia_em(texto, COR)
    assert sem_preferencia_em(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "tanto faz o preço",
        "não importa o valor",
        "tanto faz a forma de pagamento",
        "tanto faz pagar no pix",
        "o preto, por favor",
        "qual a cor mais vendida?",
        "quero o azul",
        "qualquer coisa eu te aviso",
        "",
    ],
)
def test_sem_preferencia_em_casos_negativos_para_a_cor(texto: str) -> None:
    assert not sem_preferencia_em(texto, COR)


def test_sem_preferencia_em_respeita_o_campo_citado() -> None:
    assert sem_preferencia_em("tanto faz a bateria", BAT)
    assert not sem_preferencia_em("tanto faz a bateria", COR)
    assert sem_preferencia_em("a capacidade tanto faz", CAP)
    assert sem_preferencia_em("tanto faz o armazenamento", CAP)
    assert not sem_preferencia_em("tanto faz o armazenamento", COR)


def test_sem_preferencia_em_citando_exige_o_campo_no_texto() -> None:
    assert not sem_preferencia_em("tanto faz", COR, citando=True)
    assert sem_preferencia_em("tanto faz a cor", COR, citando=True)
    assert not sem_preferencia_em("tanto faz a cor", CAP, citando=True)


# --- campo tipado e ficha ------------------------------------------------------------------


def test_campo_de_aceita_o_nome_e_o_apelido_e_recusa_o_resto() -> None:
    assert campo_de("cor") is COR
    assert campo_de(" Armazenamento ") is CAP
    assert campo_de("bateria") is BAT
    with pytest.raises(ValueError, match="preco"):
        campo_de("preco")


def test_ficha_aceita_sem_preferencia_e_a_serializa() -> None:
    ficha = Ficha.vazia().com_interesse(sem_preferencia=frozenset({COR, BAT}))
    assert ficha.interesse.sem_preferencia == {COR, BAT}
    volta = Ficha.de_dict(ficha.para_dict())
    assert volta == ficha
    assert ficha.para_dict()["interesse"]["sem_preferencia"] == ["bateria", "cor"]


def test_ficha_antiga_sem_a_chave_nao_tem_preferencia() -> None:
    assert Ficha.de_dict({"interesse": {}}).interesse.sem_preferencia == frozenset()


def test_sem_preferencia_em_capacidade_tira_a_pendencia_do_campo() -> None:
    ficha = Ficha.vazia().com_interesse(modelo=ModeloAparelho.de("iPhone 16"))
    assert Pendencia.APARELHO_CAPACIDADE in pendencias(ficha)
    livre = ficha.com_interesse(sem_preferencia=frozenset({CAP}))
    assert Pendencia.APARELHO_CAPACIDADE not in pendencias(livre)


def test_sem_preferencia_em_cor_nao_cria_nem_remove_pendencia() -> None:
    ficha = Ficha.vazia().com_interesse(modelo=ModeloAparelho.de("iPhone 16"))
    assert pendencias(ficha.com_interesse(sem_preferencia=frozenset({COR}))) == pendencias(ficha)


# --- data da compra (spec 023) --------------------------------------------------------------


@pytest.mark.parametrize(
    "texto",
    [
        "ainda não sei a data",
        "ainda nao sei quando vou comprar",
        "não sei a data ainda",
        "tanto faz a data",
        "não tenho data definida",
    ],
)
def test_sem_data_de_compra_casos_positivos(texto: str) -> None:
    assert sem_preferencia_em(texto, CampoPreferencia.DATA_COMPRA)
    assert sem_preferencia_em(texto, CampoPreferencia.DATA_COMPRA, citando=True)


@pytest.mark.parametrize(
    "texto",
    [
        "não sei a cor",
        "ainda não sei o valor",
        "tanto faz a cor",
        "quero comprar semana que vem",
        "",
    ],
)
def test_sem_data_de_compra_casos_negativos(texto: str) -> None:
    assert not sem_preferencia_em(texto, CampoPreferencia.DATA_COMPRA)


def test_nao_sei_solto_vale_para_a_data_mas_nao_para_a_cor() -> None:
    assert sem_preferencia_em("ainda não sei", CampoPreferencia.DATA_COMPRA)
    assert not sem_preferencia_em("ainda não sei", CampoPreferencia.DATA_COMPRA, citando=True)
    assert not sem_preferencia_em("ainda não sei", COR)


def test_data_compra_e_campo_tipado() -> None:
    assert campo_de("data_compra") is CampoPreferencia.DATA_COMPRA
    assert CampoPreferencia.DATA_COMPRA.value == "data_compra"


def test_condicao_e_campo_tipado_e_sobrevive_a_ficha() -> None:
    """Spec 037: "tanto faz" na condicao (novo ou seminovo) e um campo como a cor."""
    assert CampoPreferencia.CONDICAO.value == "condicao"
    assert campo_de("condicao") is CampoPreferencia.CONDICAO
    ficha = Ficha.vazia().com_interesse(sem_preferencia=frozenset({CampoPreferencia.CONDICAO}))
    assert Ficha.de_dict(ficha.para_dict()) == ficha
    assert ficha.para_dict()["interesse"]["sem_preferencia"] == ["condicao"]


@pytest.mark.parametrize(
    "texto",
    ["tanto faz novo ou seminovo", "tanto faz o seminovo", "tanto faz a condição"],
)
def test_sem_preferencia_em_condicao_citando(texto: str) -> None:
    assert sem_preferencia_em(texto, CampoPreferencia.CONDICAO, citando=True) is True


def test_sem_preferencia_em_condicao_sem_citar_vale_para_tanto_faz_solto() -> None:
    assert sem_preferencia_em("tanto faz", CampoPreferencia.CONDICAO) is True
    assert sem_preferencia_em("tanto faz o preço", CampoPreferencia.CONDICAO) is False
