"""Escolha da foto do aparelho: SKU, depois modelo + cor, depois so o modelo (sem IO)."""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

from app.domain.estoque import Condicao, ItemEstoque
from app.domain.foto import Foto, chave_destino, escolher_foto
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho


def _item(
    sku: str = "IP16-128-PRETO", modelo: str = "iPhone 16", cor: str | None = "Preto"
) -> ItemEstoque:
    return ItemEstoque(
        sku=sku,
        modelo=ModeloAparelho.de(modelo),
        capacidade=Capacidade(128),
        cor=cor,
        condicao=Condicao.NOVO,
        preco_pix=Dinheiro(Decimal(4830)),
        quantidade=2,
    )


def _foto(
    modelo: str = "iPhone 16",
    cor: str | None = None,
    sku: str | None = None,
    url: str = "http://x/midias/a.jpg",
    ordem: int = 0,
) -> Foto:
    return Foto(id=uuid4(), modelo=modelo, cor=cor, sku=sku, midia_url=url, ordem=ordem)


def test_sem_fotos_nao_escolhe_nada() -> None:
    assert escolher_foto(_item(), []) is None


def test_sku_vence_modelo_e_cor_e_modelo() -> None:
    do_sku = _foto(sku="IP16-128-PRETO", url="sku")
    por_cor = _foto(cor="Preto", url="cor")
    por_modelo = _foto(url="modelo")
    assert escolher_foto(_item(), [por_modelo, por_cor, do_sku]) == do_sku


def test_modelo_e_cor_vence_so_o_modelo() -> None:
    por_cor = _foto(cor="Preto", url="cor")
    por_modelo = _foto(url="modelo")
    assert escolher_foto(_item(), [por_modelo, por_cor]) == por_cor


def test_cai_para_o_modelo_quando_nao_ha_foto_da_cor() -> None:
    por_modelo = _foto(url="modelo")
    outra_cor = _foto(cor="Azul", url="azul")
    assert escolher_foto(_item(), [outra_cor, por_modelo]) == por_modelo


def test_sku_de_outro_item_nao_serve_nem_como_foto_do_modelo() -> None:
    de_outro = _foto(sku="IP16-256-AZUL", url="outro")
    assert escolher_foto(_item(), [de_outro]) is None


def test_modelo_diferente_nao_serve() -> None:
    assert escolher_foto(_item(), [_foto(modelo="iPhone 15")]) is None


def test_cor_em_portugues_ingles_ou_com_caixa_diferente_casa() -> None:
    por_cor = _foto(cor="black", url="cor")
    assert escolher_foto(_item(cor="Preto"), [por_cor]) == por_cor
    assert escolher_foto(_item(cor="BLACK"), [por_cor]) == por_cor


def test_modelo_com_grafia_diferente_casa() -> None:
    por_modelo = _foto(modelo="iphone16")
    assert escolher_foto(_item(), [por_modelo]) == por_modelo


def test_sku_ignora_caixa_e_espacos() -> None:
    do_sku = _foto(sku=" ip16-128-preto ")
    assert escolher_foto(_item(), [do_sku]) == do_sku


def test_item_sem_cor_so_usa_foto_do_modelo() -> None:
    por_cor = _foto(cor="Preto")
    por_modelo = _foto(url="modelo")
    assert escolher_foto(_item(cor=None), [por_cor, por_modelo]) == por_modelo


def test_empate_fica_com_a_menor_ordem() -> None:
    segunda = _foto(cor="Preto", url="2", ordem=1)
    primeira = _foto(cor="Preto", url="1", ordem=0)
    assert escolher_foto(_item(), [segunda, primeira]) == primeira


def test_chave_destino_junta_grafias_equivalentes() -> None:
    assert chave_destino("iPhone 16", "Preto", None) == chave_destino("iphone16", "black", None)
    assert chave_destino("iPhone 16", None, "SKU-1") == chave_destino(
        "iPhone 15", "Azul", " sku-1 "
    )


def test_chave_destino_distingue_cor_e_sku() -> None:
    assert chave_destino("iPhone 16", "Preto", None) != chave_destino("iPhone 16", "Azul", None)
    assert chave_destino("iPhone 16", None, None) != chave_destino("iPhone 16", "Preto", None)
    assert chave_destino("iPhone 16", None, "A") != chave_destino("iPhone 16", None, "B")


# --- exigir_cor (spec 015: foto pedida antes da escolha) -------------------------------------


def test_exigir_cor_sem_foto_da_cor_nao_cai_para_o_modelo() -> None:
    """Caso real de 2026-12-07: o cliente pediu foto da cor Desert e so havia foto do modelo."""
    por_modelo = _foto(url="modelo")
    assert escolher_foto(_item(), [por_modelo]) == por_modelo
    assert escolher_foto(_item(), [por_modelo], exigir_cor=True) is None


def test_exigir_cor_com_foto_de_outra_cor_devolve_none() -> None:
    assert escolher_foto(_item(), [_foto(cor="Azul"), _foto()], exigir_cor=True) is None


def test_exigir_cor_aceita_modelo_e_cor() -> None:
    por_cor = _foto(cor="Preto", url="cor")
    assert escolher_foto(_item(), [_foto(url="modelo"), por_cor], exigir_cor=True) == por_cor


def test_exigir_cor_aceita_sku() -> None:
    do_sku = _foto(sku="IP16-128-PRETO", url="sku")
    assert escolher_foto(_item(), [_foto(url="modelo"), do_sku], exigir_cor=True) == do_sku


def test_exigir_cor_com_item_sem_cor_so_aceita_sku() -> None:
    assert escolher_foto(_item(cor=None), [_foto(url="modelo")], exigir_cor=True) is None
    do_sku = _foto(sku="IP16-128-PRETO")
    assert escolher_foto(_item(cor=None), [do_sku], exigir_cor=True) == do_sku
