"""Gancho `marca_pedida` (spec 060, EQ-464): a marca que o cliente disse vale ate a recomendacao.

Caso de 2026-12-18: a marca veio na 1a mensagem ("to procurando uma sugestao de iphone para minha
mae") e o uso, duas mensagens depois ("mais pra trabalho mesmo"). A fala do turno da recomendacao
nao tinha a marca e o modelo "iPhone" nunca entra na ficha: a IA recomendou aparelho de outra
marca. O codigo guarda a ultima marca dita em `estado.marca_pedida`.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, marca_pedida
from app.application.config.modelos import PerfilLoja
from tests.unit.application.agente.apoio_ferramentas import HOJE


def _ctx(*textos: str) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja("Loja Demo Celulares", "Lucas", "Rua A, 1", {}, ""),
        textos=textos,
        hoje=HOJE,
        agora=datetime(2026, 12, 18, 15, 0, tzinfo=UTC),
    )


async def test_grava_a_marca_dita() -> None:
    r = await marca_pedida.processar(
        _ctx("to procurando uma sugestao de iphone"), EstadoAtendimento()
    )
    assert r.estado.marca_pedida == "Apple"
    assert not r.notas and r.resposta_direta is None


async def test_marca_nova_substitui_a_antiga() -> None:
    estado = replace(EstadoAtendimento(), marca_pedida="Apple")
    r = await marca_pedida.processar(_ctx("pensando bem, quero um Samsung"), estado)
    assert r.estado.marca_pedida == "Samsung"


async def test_a_ultima_marca_dita_no_turno_vale() -> None:
    r = await marca_pedida.processar(
        _ctx("quero um iphone", "melhor um samsung"), EstadoAtendimento()
    )
    assert r.estado.marca_pedida == "Samsung"


async def test_marca_ambigua_nao_grava_nem_apaga() -> None:
    estado = replace(EstadoAtendimento(), marca_pedida="Apple")
    r = await marca_pedida.processar(_ctx("iphone ou samsung, qual vale mais?"), estado)
    assert r.estado.marca_pedida == "Apple"
    vazio = await marca_pedida.processar(
        _ctx("iphone ou samsung, qual vale mais?"), EstadoAtendimento()
    )
    assert vazio.estado.marca_pedida is None


async def test_fala_sem_marca_nao_apaga() -> None:
    estado = replace(EstadoAtendimento(), marca_pedida="Apple")
    r = await marca_pedida.processar(_ctx("mais pra trabalho mesmo"), estado)
    assert r.estado is estado


async def test_marca_do_aparelho_dele_nao_conta() -> None:
    """ "tenho um Samsung velho" e o aparelho do cliente, nao o pedido (mesma regra da fala)."""
    r = await marca_pedida.processar(_ctx("tenho um Samsung A10 velho"), EstadoAtendimento())
    assert r.estado.marca_pedida is None
