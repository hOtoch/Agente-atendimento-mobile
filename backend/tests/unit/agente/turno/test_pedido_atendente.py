"""Pedido de pessoa: forca o handoff; depois do retorno automatico da IA, so reavisa o vendedor."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.pedido_atendente import processar
from app.application.agente.turno.tipos import ContextoTurno
from app.application.config.modelos import PerfilLoja

_CTX = ContextoTurno(
    loja_id=uuid4(),
    lead_id=uuid4(),
    conversa_id=uuid4(),
    perfil=PerfilLoja("Loja", "simpático", "", {}, ""),
    textos=("quero falar com uma pessoa",),
    hoje=date(2026, 11, 30),
    agora=datetime(2026, 11, 30, 12, 0, tzinfo=UTC),
)


async def test_pedido_forca_o_handoff() -> None:
    r = await processar(_CTX, EstadoAtendimento())
    assert r.forcar_handoff == "pedido_do_cliente"
    assert not r.estado.reavisar_vendedor


async def test_depois_do_retorno_reavisa() -> None:
    estado = EstadoAtendimento(ia_retornou=True)
    r = await processar(_CTX, estado)
    assert r.forcar_handoff is None
    assert r.estado.reavisar_vendedor is True
    assert r.estado.ia_retornou is True
    assert any("já foi avisado" in n for n in r.notas)


async def test_depois_do_retorno_sem_pedido_nao_faz_nada() -> None:
    estado = EstadoAtendimento(ia_retornou=True)
    r = await processar(replace(_CTX, textos=("e o preço do 16?",)), estado)
    assert r.forcar_handoff is None and r.estado == estado and r.notas == ()


async def test_depois_da_devolucao_manual_o_pedido_continua_transferindo() -> None:
    estado = EstadoAtendimento(devolvida_a_ia=True)
    r = await processar(_CTX, estado)
    assert r.forcar_handoff == "pedido_do_cliente"


async def test_ja_transferido_nao_forca_de_novo() -> None:
    estado = EstadoAtendimento(handoff_solicitado=True)
    r = await processar(_CTX, estado)
    assert r.forcar_handoff is None and not r.estado.reavisar_vendedor
