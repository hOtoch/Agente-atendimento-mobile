"""Motivos validos de transferencia e deteccao de pos-venda."""

from __future__ import annotations

import pytest

from app.domain.transferencia import MotivoTransferencia, fala_de_pos_venda, motivo_valido


def test_valores_estaveis() -> None:
    assert {m.value for m in MotivoTransferencia} == {
        "pedido_do_cliente",
        "pos_venda",
        "avaliacao_na_loja",
        "acordo_fechado",
    }


@pytest.mark.parametrize("motivo", list(MotivoTransferencia))
def test_motivo_valido_aceita_os_da_lista(motivo: MotivoTransferencia) -> None:
    assert motivo_valido(motivo.value) is motivo


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("  Pos-Venda ", MotivoTransferencia.POS_VENDA),
        ("pós venda", MotivoTransferencia.POS_VENDA),
        ("ACORDO_FECHADO", MotivoTransferencia.ACORDO_FECHADO),
        ("avaliacao na loja", MotivoTransferencia.AVALIACAO_NA_LOJA),
    ],
)
def test_motivo_valido_normaliza(texto: str, esperado: MotivoTransferencia) -> None:
    assert motivo_valido(texto) is esperado


@pytest.mark.parametrize(
    "texto",
    ["", "   ", "brinde", "acessorio", "cliente irritado", "garantia", "negociacao", "outro"],
)
def test_motivo_fora_da_lista_e_recusado(texto: str) -> None:
    assert motivo_valido(texto) is None


@pytest.mark.parametrize(
    "texto",
    [
        "o celular que comprei aí semana passada parou de carregar",
        "quero reclamar da compra",
        "vou no procon",
        "comprei aqui na loja e veio com defeito",
        "meu iphone que comprei com vocês não liga mais",
        "Quero fazer uma reclamação, o aparelho que comprei está com problema",
        "a tela do celular que comprei aí trincou sozinha",
    ],
)
def test_pos_venda(texto: str) -> None:
    assert fala_de_pos_venda(texto) is True


@pytest.mark.parametrize(
    "texto",
    [
        "quanto custa o 15?",
        "tem garantia?",
        "porra, quanto é?",
        "quero comprar um iphone 15",
        "vocês entregam?",
        "tem celular com defeito de fábrica barato? brincadeira",
        "",
    ],
)
def test_nao_e_pos_venda(texto: str) -> None:
    assert fala_de_pos_venda(texto) is False


@pytest.mark.parametrize(
    "texto",
    ["posso pagar a compra no pix?", "qual o processo de troca do meu usado?", "troca do aparelho"],
)
def test_conversa_de_venda_nao_e_pos_venda(texto: str) -> None:
    assert fala_de_pos_venda(texto) is False
