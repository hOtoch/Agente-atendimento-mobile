"""Catalogo limpo na entrada do estoque: cor normalizada, itens iguais somados, relatorio."""

from __future__ import annotations

from decimal import Decimal

from app.application.catalogo_estoque import normalizar_catalogo
from app.application.config.modelos import LinhaEstoqueLocal
from app.domain.estoque import Condicao
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho


def linha(
    sku: str,
    cor: str = "Black Titanium",
    *,
    modelo: str = "iPhone 16 Pro",
    gb: int = 256,
    condicao: Condicao = Condicao.NOVO,
    qtd: int = 1,
    bateria: int | None = None,
    preco: int = 7000,
    erp_id: int | None = None,
) -> LinhaEstoqueLocal:
    return LinhaEstoqueLocal(
        sku=sku,
        modelo=ModeloAparelho.de(modelo),
        capacidade=Capacidade(gb),
        cor=cor,
        condicao=condicao,
        preco_pix=Dinheiro(Decimal(preco)),
        quantidade=qtd,
        bateria_pct=bateria,
        erp_produto_id=erp_id,
    )


def test_cor_vira_o_nome_canonico_antes_de_gravar() -> None:
    r = normalizar_catalogo([linha("A", "Deserte Titanium"), linha("B", "Titânio Natural", gb=128)])
    assert [x.cor for x in r.linhas] == ["Desert Titanium", "Natural Titanium"]


def test_cor_desconhecida_fica_como_veio_e_vai_para_o_relatorio() -> None:
    r = normalizar_catalogo(
        [linha("A", "Xablau"), linha("B", "Xablau", gb=128), linha("C", "Azul Bebe", gb=512)]
    )
    assert [x.cor for x in r.linhas] == ["Xablau", "Xablau", "Azul Bebe"]
    assert r.cores_desconhecidas == {"Xablau": 2, "Azul Bebe": 1}


def test_cor_nao_informada_nao_entra_no_relatorio() -> None:
    r = normalizar_catalogo([linha("A", "não informada")])
    assert r.cores_desconhecidas == {}
    assert r.linhas[0].cor == "não informada"


def test_novos_iguais_somam_a_quantidade_e_ficam_com_a_primeira_linha() -> None:
    r = normalizar_catalogo(
        [
            linha("A", "Deserte Titanium", qtd=2, erp_id=11),
            linha("B", "Desert Titanium", qtd=3, erp_id=12),
            linha("C", "Titânio Deserto", qtd=1, erp_id=13),
        ]
    )
    assert len(r.linhas) == 1
    unica = r.linhas[0]
    assert (unica.sku, unica.quantidade, unica.erp_produto_id) == ("A", 6, 11)
    assert r.mesclados == 2


def test_seminovos_com_bateria_diferente_continuam_distintos() -> None:
    semi = Condicao.SEMINOVO
    r = normalizar_catalogo(
        [
            linha("A", condicao=semi, bateria=85),
            linha("B", condicao=semi, bateria=92),
            linha("C", condicao=semi, bateria=85, qtd=2),
        ]
    )
    assert sorted((x.sku, x.bateria_pct, x.quantidade) for x in r.linhas) == [
        ("A", 85, 3),
        ("B", 92, 1),
    ]


def test_capacidade_condicao_e_modelo_diferentes_nao_se_misturam() -> None:
    r = normalizar_catalogo(
        [
            linha("A"),
            linha("B", gb=512),
            linha("C", condicao=Condicao.SEMINOVO),
            linha("D", modelo="iPhone 16 Pro Max"),
        ]
    )
    assert len(r.linhas) == 4
    assert r.mesclados == 0


def test_mantem_a_ordem_da_primeira_ocorrencia() -> None:
    r = normalizar_catalogo([linha("A", gb=128), linha("B", gb=256), linha("C", gb=128)])
    assert [x.sku for x in r.linhas] == ["A", "B"]


def test_normalizar_duas_vezes_da_o_mesmo_resultado() -> None:
    primeira = normalizar_catalogo([linha("A", "Deserte Titanium"), linha("B", "Preto", qtd=2)])
    segunda = normalizar_catalogo(primeira.linhas)
    assert segunda.linhas == primeira.linhas
    assert segunda.mesclados == 0
