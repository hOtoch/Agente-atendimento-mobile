"""Mapeamento puro do item cru de `list_inventory` (Mercado Phone) para o estoque local.

`item_cadastro` traduz o item cru num `ItemCadastro` neutro; quem decide (aparelho, pendente ou
descarte) e `traduzir`, com as regras da loja (spec 042). Aqui os dois juntos, com as regras
padrao, reproduzem o que o mapeamento antigo fazia nos casos sem ambiguidade. Dados sinteticos.
"""

from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from app.adapters.outbound.mercadophone.mapear import (
    item_cadastro,
    item_da_loja,
    linha_de_estoque,
    mapa_de_marcas,
    mapear_forma_pagamento,
)
from app.application.config.modelos import LinhaEstoqueLocal
from app.domain.cadastro_erp import (
    AparelhoTraduzido,
    Descartado,
    ItemCadastro,
    MotivoPendencia,
    Pendente,
    RegrasCadastroErp,
)
from app.domain.cadastro_erp_traducao import traduzir
from app.domain.estoque import Condicao
from app.domain.oferta import MotivoDescarte
from app.domain.taxas_erp import FormaPagamentoErp
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

MARCAS = {501: "Apple", 502: "Samsung"}
PADRAO = RegrasCadastroErp.padrao()


def bruto(**mudancas: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": 9001,
        "sku": "TESTE-0001",
        "aparelhoDescricao": "IPHONE 15 PRO",
        "descricao": None,
        "quantidade": 1.0,
        "disponibilidade": "Disponível para venda",
        "produtoDisponibilidadeId": 1,
        "marcaId": 501,
        "tipoProdutoId": "77",
        "tipoProdutoDescricao": "Celular",
        "gbId": 90,
        "gbDescricao": "256gb",
        "corId": 134,
        "corDescricao": "PRETO",
        "estadoProdutoId": 24037,
        "estadoProdutoDescricao": "SEMINOVO",
        "saudeBateria": None,
        "valorCusto": 3000,
        "valorVenda": 4200,
        "valorVenda2": 0,
        "valorVenda3": 0,
        "obs": "Loja A",
        "snAcessorio": 0,
        "snPeca": 0,
        "snServico": 0,
        "dataEntrada": "2026-10-01",
        "imei": None,
    }
    return base | mudancas


def cadastro(regras: RegrasCadastroErp = PADRAO, **mudancas: Any) -> Any:
    item = item_cadastro(bruto(**mudancas), MARCAS)
    assert item is not None
    return traduzir(item, regras)


def linha(**mudancas: Any) -> LinhaEstoqueLocal:
    resultado = cadastro(**mudancas)
    assert isinstance(resultado, AparelhoTraduzido), resultado
    return linha_de_estoque(resultado)


def descarte(regras: RegrasCadastroErp = PADRAO, **mudancas: Any) -> Descartado:
    resultado = cadastro(regras, **mudancas)
    assert isinstance(resultado, Descartado), resultado
    return resultado


def pendente(regras: RegrasCadastroErp = PADRAO, **mudancas: Any) -> Pendente:
    resultado = cadastro(regras, **mudancas)
    assert isinstance(resultado, Pendente), resultado
    return resultado


# --- item cru -> ItemCadastro ---


def test_item_cadastro_copia_os_campos_do_erp() -> None:
    item = item_cadastro(
        bruto(
            descricao="9001 - IPHONE 15 PRO - PRETO - 256gb",
            saudeBateria=0.86,
            imei="350000000000001",
        ),
        MARCAS,
    )
    assert item == ItemCadastro(
        erp_produto_id=9001,
        sku="TESTE-0001",
        tipo="Celular",
        acessorio=False,
        peca=False,
        servico=False,
        disponibilidade="Disponível para venda",
        quantidade=1,
        preco=Dinheiro.de(Decimal("4200")),
        modelo_texto="IPHONE 15 PRO",
        descricao="9001 - IPHONE 15 PRO - PRETO - 256gb",
        marca="Apple",
        estado_texto="SEMINOVO",
        estado_id=24037,
        capacidade_texto="256gb",
        capacidade_id=90,
        cor_texto="PRETO",
        bateria_pct=86,
        tem_imei=True,
    )


@pytest.mark.parametrize("id_", [None, "abc", True])
def test_item_sem_id_valido_e_malformado(id_: Any) -> None:
    assert item_cadastro(bruto(id=id_), MARCAS) is None


@pytest.mark.parametrize("lixo", ["lixo", None, 3, ["x"]])
def test_item_que_nao_e_objeto_e_malformado(lixo: Any) -> None:
    assert item_cadastro(lixo, MARCAS) is None


def test_flags_de_acessorio_peca_e_servico() -> None:
    item = item_cadastro(bruto(snAcessorio=1, snPeca="1", snServico=True), MARCAS)
    assert item is not None
    assert (item.acessorio, item.peca, item.servico) == (True, True, True)
    assert descarte(snAcessorio=1).motivo is MotivoDescarte.NAO_E_CELULAR
    assert descarte(snPeca=1).motivo is MotivoDescarte.NAO_E_CELULAR
    assert descarte(snServico=1).motivo is MotivoDescarte.NAO_E_CELULAR


@pytest.mark.parametrize(
    ("imei", "imei2", "esperado"),
    [
        (None, None, False),
        ("", "  ", False),
        ("350000000000001", None, True),
        (None, "350000000000002", True),
        (0, None, False),
    ],
)
def test_tem_imei_olha_imei_e_imei2_sem_guardar_o_numero(
    imei: Any, imei2: Any, esperado: bool
) -> None:
    item = item_cadastro(bruto(imei=imei, imei2=imei2), MARCAS)
    assert item is not None and item.tem_imei is esperado


def test_marca_vem_do_mapa_do_erp_e_fica_none_sem_ela() -> None:
    assert item_cadastro(bruto(marcaId=502), MARCAS).marca == "Samsung"  # type: ignore[union-attr]
    assert item_cadastro(bruto(marcaId=999), MARCAS).marca is None  # type: ignore[union-attr]
    assert item_cadastro(bruto(marcaId=None), MARCAS).marca is None  # type: ignore[union-attr]


def test_sku_do_erp_e_preservado_e_sem_sku_usa_mp_id() -> None:
    assert linha(sku="  ABC-1 ").sku == "ABC-1"
    assert linha(sku=None, id=77).sku == "MP-77"
    assert linha(sku="  ", id=78).sku == "MP-78"


def test_descarte_carrega_sku_e_id_do_erp() -> None:
    d = descarte(valorVenda=0.01)
    assert (d.sku, d.erp_produto_id) == ("TESTE-0001", 9001)
    assert descarte(sku=None, id=55, valorVenda=0).sku == "MP-55"


# --- regras padrao: o que o mapeamento antigo importava continua igual ---


def test_item_completo_vira_linha_de_estoque_local() -> None:
    r = linha()
    assert r.erp_produto_id == 9001
    assert r.sku == "TESTE-0001"
    assert r.modelo == ModeloAparelho.de("iPhone 15 Pro")
    assert r.capacidade == Capacidade(256)
    assert r.cor == "Preto"
    assert r.condicao is Condicao.SEMINOVO
    assert r.preco_pix == Dinheiro.de(Decimal("4200"))
    assert r.quantidade == 1
    assert r.bateria_pct is None


@pytest.mark.parametrize(
    ("estado", "esperado"),
    [
        ("LACRADO", Condicao.NOVO),
        ("NOVO", Condicao.NOVO),
        ("novo", Condicao.NOVO),
        ("SEMINOVO", Condicao.SEMINOVO),
        ("SEMI NOVO", Condicao.SEMINOVO),
        ("Semi-Novo", Condicao.SEMINOVO),
        ("  SEMINOVO ", Condicao.SEMINOVO),
    ],
)
def test_estado_do_erp_vira_condicao(estado: str, esperado: Condicao) -> None:
    assert linha(estadoProdutoDescricao=estado).condicao is esperado


@pytest.mark.parametrize("estado", [None, "", "  ", "NÃO INFORMADO", "DEFEITO"])
def test_estado_ausente_ou_desconhecido_espera_a_loja(estado: str | None) -> None:
    """Antes era descarte (`estado_nao_informado`); agora a loja confirma o estado."""
    p = pendente(estadoProdutoDescricao=estado)
    assert p.motivos == (MotivoPendencia.ESTADO_INCERTO,)


@pytest.mark.parametrize(
    ("saude", "esperado"),
    [(0.86, 86), (0.855, 86), (1.0, 100), (86, 86), (86.4, 86), (Decimal("0.9"), 90)],
)
def test_bateria_do_seminovo_vira_percentual_inteiro(saude: Any, esperado: int) -> None:
    r = linha(estadoProdutoDescricao="SEMINOVO", saudeBateria=saude)
    assert r.bateria_pct == esperado


@pytest.mark.parametrize("saude", [None, 0, 0.0, -1, 250, "abc", True])
def test_bateria_vazia_ou_invalida_vira_none(saude: Any) -> None:
    assert linha(saudeBateria=saude).bateria_pct is None


@pytest.mark.parametrize("estado", ["NOVO", "LACRADO"])
def test_novo_nunca_leva_bateria(estado: str) -> None:
    r = linha(estadoProdutoDescricao=estado, saudeBateria=0.86)
    assert r.condicao is Condicao.NOVO
    assert r.bateria_pct is None


@pytest.mark.parametrize(
    ("gb", "esperado"),
    [("128gb", 128), ("64gb", 64), ("1TB", 1024), ("8GB", 8), (" 256GB ", 256)],
)
def test_capacidade_do_erp(gb: str, esperado: int) -> None:
    assert linha(gbDescricao=gb).capacidade == Capacidade(esperado)


@pytest.mark.parametrize("gb", [None, "", "  ", "grande", "0gb"])
def test_capacidade_ausente_ou_invalida_espera_a_loja(gb: str | None) -> None:
    p = pendente(gbDescricao=gb)
    assert p.motivos == (MotivoPendencia.CAPACIDADE_INCERTA,)


@pytest.mark.parametrize("cor", [None, "", "   "])
def test_cor_vazia_vira_nao_informada(cor: str | None) -> None:
    assert linha(corDescricao=cor).cor == "não informada"


def test_cor_e_normalizada_em_title_case() -> None:
    assert linha(corDescricao="TITÂNIO  NATURAL").cor == "Titânio Natural"


@pytest.mark.parametrize("valor", [None, 0, 0.0, 0.01, "0.01", -3])
def test_sem_preco(valor: Any) -> None:
    assert descarte(valorVenda=valor).motivo is MotivoDescarte.SEM_PRECO


def test_preco_vem_de_valor_venda_e_ignora_as_outras_tabelas_e_o_custo() -> None:
    r = linha(valorVenda=4199.9, valorVenda2=3900, valorVenda3=3800, valorCusto=100)
    assert r.preco_pix == Dinheiro.de(Decimal("4199.90"))


def test_preco_nunca_usa_float_binario() -> None:
    assert linha(valorVenda=0.1 + 0.2 + 1000).preco_pix.valor == Decimal("1000.30")


@pytest.mark.parametrize("quantidade", [0, 0.0, -1.0, None, 0.4])
def test_sem_quantidade(quantidade: Any) -> None:
    assert descarte(quantidade=quantidade).motivo is MotivoDescarte.SEM_QUANTIDADE


def test_quantidade_float_vira_inteiro() -> None:
    assert linha(quantidade=3.0).quantidade == 3


@pytest.mark.parametrize("disponibilidade", [None, ""])
def test_sem_disponibilidade_e_indisponivel(disponibilidade: str | None) -> None:
    assert descarte(disponibilidade=disponibilidade).motivo is MotivoDescarte.INDISPONIVEL


@pytest.mark.parametrize("disponibilidade", ["Laboratório", "Reservado"])
def test_disponibilidade_nova_espera_a_loja_e_depois_da_regra_e_descartada(
    disponibilidade: str,
) -> None:
    p = pendente(disponibilidade=disponibilidade)
    assert p.motivos == (MotivoPendencia.DISPONIBILIDADE_NAO_CLASSIFICADA,)
    regras = replace(PADRAO, indisponiveis=frozenset({"laboratorio", "reservado"}))
    assert descarte(regras, disponibilidade=disponibilidade).motivo is MotivoDescarte.INDISPONIVEL


def test_disponivel_para_venda_tolera_caixa_e_acento() -> None:
    assert isinstance(cadastro(disponibilidade="DISPONIVEL PARA VENDA"), AparelhoTraduzido)


@pytest.mark.parametrize(
    "tipo",
    ["Tablet", "Áudio", "TV e vídeo", "Games", "Relógio", "Informática e internet", "Acessorios"],
)
def test_categoria_que_a_loja_marcou_como_fora(tipo: str) -> None:
    regras = replace(PADRAO, tipos_fora=frozenset({tipo.lower()}))
    d = descarte(regras, tipoProdutoDescricao=tipo, aparelhoDescricao="TABLET X", marcaId=None)
    assert d.motivo is MotivoDescarte.NAO_E_CELULAR


def test_categoria_nova_que_parece_celular_espera_a_loja() -> None:
    p = pendente(tipoProdutoDescricao="SMARTPHONE")
    assert MotivoPendencia.TIPO_NAO_CLASSIFICADO in p.motivos


def test_categoria_nova_que_nao_parece_celular_e_descartada() -> None:
    d = descarte(tipoProdutoDescricao="Games", aparelhoDescricao="VIDEOGAME X", marcaId=None)
    assert d.motivo is MotivoDescarte.NAO_E_CELULAR


def test_tipo_celular_tolera_caixa() -> None:
    assert isinstance(cadastro(tipoProdutoDescricao="CELULAR"), AparelhoTraduzido)


@pytest.mark.parametrize("modelo", [None, "", "   "])
def test_modelo_vazio_espera_a_loja(modelo: str | None) -> None:
    p = pendente(aparelhoDescricao=modelo, marcaId=None)
    assert MotivoPendencia.MODELO_INCERTO in p.motivos


def test_modelo_com_erro_de_digitacao_passa_normalizado_sem_virar_canonico() -> None:
    r = linha(aparelhoDescricao="IPHONE 15 PRO MAXX")
    assert r.modelo.conhecido is False
    assert r.modelo.nome == "iPhone 15 Pro Maxx"


def test_marca_resolvida_pelo_mapa_do_erp() -> None:
    r = linha(aparelhoDescricao="GALAXY S24", marcaId=502)
    assert r.modelo.marca == "Samsung"
    assert r.modelo.nome == "Galaxy S24"


def test_sem_marca_e_nome_de_iphone_infere_apple() -> None:
    r = linha(marcaId=999)
    assert r.modelo == ModeloAparelho.de("iPhone 15 Pro", "Apple")
    assert linha(marcaId=None).modelo.marca == "Apple"


def test_sem_marca_e_nome_que_nao_e_iphone_espera_a_loja_com_a_marca_sugerida() -> None:
    p = pendente(aparelhoDescricao="GALAXY S24", marcaId=999)
    assert MotivoPendencia.MODELO_INCERTO in p.motivos
    assert p.parcial.marca == "Samsung"


# --- filtro da loja ---


@pytest.mark.parametrize(
    ("obs", "filtro", "casa"),
    [
        ("Loja A", "Loja A", True),
        ("loja a", "Loja A", True),
        ("Loja A | Outra anotação", "Loja A", True),
        ("Loja A - vitrine", "Loja A", True),
        ("Loja B", "Loja A", False),
        ("Loja B | Loja A", "Loja A", False),
        ("Loja AB", "Loja A", False),
        (None, "Loja A", False),
        ("", "Loja A", False),
    ],
)
def test_filtro_loja_casa_com_o_comeco_do_obs_antes_do_separador(
    obs: str | None, filtro: str, casa: bool
) -> None:
    assert item_da_loja(bruto(obs=obs), filtro) is casa


def test_sem_filtro_todas_as_lojas_entram() -> None:
    assert item_da_loja(bruto(obs="Loja B"), None) is True
    assert item_da_loja(bruto(obs="Loja B"), "  ") is True


def test_mapa_de_marcas_a_partir_do_list_brands() -> None:
    brands = [{"id": 501, "name": "Apple"}, {"id": 502, "name": " Samsung "}, {"id": 1}, "x"]
    assert mapa_de_marcas(brands) == {501: "Apple", 502: "Samsung"}  # type: ignore[arg-type]


# -- mapear_forma_pagamento (spec 038, EQ-265) --


def test_forma_pagamento_com_taxas() -> None:
    forma = mapear_forma_pagamento(
        {
            "id": 7,
            "name": "  Cartão  de Crédito ",
            "snAtivo": 1,
            "taxas": [{"parcela": 1, "percentual": 3.19}, {"parcela": "2", "percentual": 5}],
        }
    )
    assert forma == FormaPagamentoErp(
        nome="Cartão de Crédito", ativa=True, taxas=((1, Decimal("3.19")), (2, Decimal("5")))
    )


def test_forma_pagamento_percentual_em_texto_com_virgula() -> None:
    forma = mapear_forma_pagamento(
        {
            "name": "CREDITO",
            "taxas": [{"parcela": 1, "percentual": "2,99"}, {"parcela": 2, "percentual": " 4,5% "}],
        }
    )
    assert forma is not None
    assert forma.taxas == ((1, Decimal("2.99")), (2, Decimal("4.5")))


@pytest.mark.parametrize(
    ("sn_ativo", "esperada"),
    [(1, True), ("1", True), (True, True), (None, True), (0, False), ("0", False), (False, False)],
)
def test_forma_pagamento_ativa(sn_ativo: Any, esperada: bool) -> None:
    forma = mapear_forma_pagamento({"name": "PIX", "snAtivo": sn_ativo})
    assert forma is not None and forma.ativa is esperada


def test_forma_pagamento_sem_snativo_e_sem_taxas_e_ativa_e_vazia() -> None:
    assert mapear_forma_pagamento({"name": "PIX"}) == FormaPagamentoErp("PIX", True, ())


@pytest.mark.parametrize(
    "bruto_item",
    [{}, {"name": ""}, {"name": "  "}, {"name": 5}, {"id": 1}, "texto", None, 3],
)
def test_forma_pagamento_sem_nome_ou_malformada_e_descartada(bruto_item: Any) -> None:
    assert mapear_forma_pagamento(bruto_item) is None


def test_forma_pagamento_descarta_so_a_taxa_malformada() -> None:
    forma = mapear_forma_pagamento(
        {
            "name": "CREDITO",
            "taxas": [
                {"parcela": 1, "percentual": 3},
                {"parcela": "x", "percentual": 3},
                {"parcela": 2, "percentual": "abc"},
                {"parcela": 3},
                {"percentual": 4},
                {"parcela": True, "percentual": 1},
                {"parcela": 4, "percentual": float("nan")},
                "lixo",
                {"parcela": 5, "percentual": 7},
            ],
        }
    )
    assert forma is not None
    assert forma.taxas == ((1, Decimal("3")), (5, Decimal("7")))


def test_forma_pagamento_taxas_que_nao_e_lista_vira_vazia() -> None:
    forma = mapear_forma_pagamento({"name": "CREDITO", "taxas": {"parcela": 1}})
    assert forma == FormaPagamentoErp("CREDITO", True, ())


def test_forma_pagamento_nao_valida_regra_de_negocio() -> None:
    """Parcela 0/25 ou percentual negativo passam: quem valida e o dominio."""
    forma = mapear_forma_pagamento(
        {
            "name": "CREDITO",
            "taxas": [{"parcela": 0, "percentual": -1}, {"parcela": 25, "percentual": 200}],
        }
    )
    assert forma is not None
    assert forma.taxas == ((0, Decimal("-1")), (25, Decimal("200")))
