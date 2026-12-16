"""`confirmar_pedido` com a ficha desatualizada pelo desconto (spec 028, critério 8)."""

from __future__ import annotations

from dataclasses import replace

from app.application.agente.estado import EstadoAtendimento
from tests.unit.agente.ferramentas.test_negociacao import PEDIR_DESCONTO, PIX_HOJE, SEM_USADO
from tests.unit.application.agente.apoio_ferramentas import (
    INTERESSE_16,
    Ambiente,
    criar_ambiente,
    na_rodada,
)

VAZIO = EstadoAtendimento(nome_cliente="Ana")


async def _ficha_pix(amb: Ambiente) -> EstadoAtendimento:
    estado, _ = await amb.seq(
        VAZIO,
        ("registrar_interesse", INTERESSE_16),
        ("consultar_estoque", INTERESSE_16),
        ("registrar_usado", SEM_USADO),
        ("registrar_compra", PIX_HOJE),
        ("calcular_proposta", {}),
    )
    assert estado.confirmacao is not None
    return estado


async def test_confirmar_recusa_com_a_ficha_desatualizada_pelo_desconto() -> None:
    """O desconto liberado com a ficha no ar a deixa desatualizada: o "sim" do cliente ao valor
    novo nao confirma o pedido; a instrucao manda refazer a ficha com `calcular_proposta`."""
    amb = await criar_ambiente()
    estado = await _ficha_pix(amb)
    desconto = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    assert desconto.estado.ficha_desatualizada is True

    r = await na_rodada(amb, "r3", "sim, fechado").rodar("confirmar_pedido", {}, desconto.estado)

    assert r.erro and not r.estado.pedido_confirmado
    assert "desatualizada" in r.conteudo["erro"] and "calcular_proposta" in r.conteudo["erro"]


async def test_trava_vale_mesmo_com_a_confirmacao_antiga_ainda_no_estado() -> None:
    """A flag basta: mesmo com a confirmacao da ficha velha no estado (e a proposta igual a ela),
    o pedido nao e confirmado enquanto a ficha estiver desatualizada."""
    amb = await criar_ambiente()
    estado = await _ficha_pix(amb)
    estado = replace(estado, ficha_desatualizada=True)

    r = await na_rodada(amb, "r3", "sim, fechado").rodar("confirmar_pedido", {}, estado)

    assert r.erro and not r.estado.pedido_confirmado
    assert "calcular_proposta" in r.conteudo["erro"]


async def test_ficha_em_dia_continua_confirmando() -> None:
    amb = await criar_ambiente()
    estado = await _ficha_pix(amb)
    assert estado.ficha_desatualizada is False

    r = await na_rodada(amb, "r3", "sim, fechado").rodar("confirmar_pedido", {}, estado)

    assert not r.erro and r.estado.pedido_confirmado
