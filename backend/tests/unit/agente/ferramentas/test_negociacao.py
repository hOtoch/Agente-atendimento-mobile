"""`liberar_desconto`: brinde so anota, sem transbordo; acima do teto continua passando."""

from __future__ import annotations

from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.domain.valores import Dinheiro
from tests.unit.application.agente.apoio_ferramentas import (
    COMPRA_HOJE_12X,
    INTERESSE_16,
    USADO_EXEMPLO,
    Ambiente,
    criar_ambiente,
    na_rodada,
)

VAZIO = EstadoAtendimento()


async def _com_ficha(amb: Ambiente) -> EstadoAtendimento:
    estado, _ = await amb.seq(
        VAZIO,
        ("registrar_interesse", INTERESSE_16),
        ("consultar_estoque", INTERESSE_16),
        ("registrar_usado", USADO_EXEMPLO),
        ("registrar_compra", COMPRA_HOJE_12X),
        ("calcular_proposta", {}),
    )
    return estado


def _brinde(motivo: str) -> dict[str, Any]:
    return {"pedido": "brinde_ou_beneficio", "motivo": motivo}


async def test_brinde_anota_sem_transbordo() -> None:
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", _brinde("quer uma capinha"), estado)
    assert not r.erro
    assert not r.estado.handoff_solicitado and r.estado.negociacao is None
    assert r.estado.brindes_pedidos == ("quer uma capinha",)
    assert r.estado.desconto.liberado == Dinheiro.zero()
    assert r.conteudo["status"] == "ok" and "fechar" in r.conteudo["mensagem"]


async def test_brinde_repetido_nao_duplica_e_novo_brinde_acumula() -> None:
    amb = await criar_ambiente()
    estado, _ = await amb.seq(
        VAZIO,
        ("liberar_desconto", _brinde("quer uma capinha")),
        ("liberar_desconto", _brinde("quer uma capinha")),
        ("liberar_desconto", _brinde("e um fone de brinde")),
    )
    assert estado.brindes_pedidos == ("quer uma capinha", "e um fone de brinde")
    assert not estado.handoff_solicitado


async def test_brinde_nao_mexe_no_desconto_ja_liberado() -> None:
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)
    d = await na_rodada(amb, "r2").rodar(
        "liberar_desconto", {"pedido": "mais_desconto", "motivo": "pediu"}, estado
    )
    liberado = d.estado.desconto.liberado
    assert liberado > Dinheiro.zero()
    r = await na_rodada(amb, "r3").rodar("liberar_desconto", _brinde("uma capinha"), d.estado)
    assert r.estado.desconto.liberado == liberado and not r.estado.handoff_solicitado


async def test_desconto_acima_do_teto_continua_passando_ao_vendedor() -> None:
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)
    teto = (await amb.casos.obter_preco(amb.loja_id)).politica.teto  # type: ignore[union-attr]
    for n in range(10):
        r = await na_rodada(amb, f"r{n + 2}").rodar(
            "liberar_desconto", {"pedido": "mais_desconto", "motivo": "quer mais"}, estado
        )
        assert not r.erro
        estado = r.estado
        if estado.handoff_solicitado:
            break
    assert estado.handoff_solicitado and estado.motivo_handoff == "negociacao"
    assert estado.negociacao is not None and estado.negociacao["motivo"] == "acima_do_teto"
    assert estado.desconto.liberado == teto
