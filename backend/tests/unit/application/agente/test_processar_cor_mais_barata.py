"""Turno inteiro (ProcessarConversa, ferramentas reais, FakeLLM): desconto depois do preco.

Spec 023, caso da rodada 4 (2026-12-09): o cliente viu o preco da cor mais cara, disse que achou
caro, e a IA seguiu sem avisar da cor mais barata. O gancho `cor_mais_barata` recebe o estoque e a
config pelo `ContextoTurno` (ligacao feita em `_contexto_turno`).
"""

from __future__ import annotations

from dataclasses import replace

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ganchos_padrao

from .apoio_ferramentas import item
from .apoio_processar import Cenario, criar_cenario, texto

RESPOSTA = "Entendo, é um valor importante mesmo. Quer seguir com ele?"
MOSTRADO = {"sku": "IP15-128-CARO", "preco_pix": "4399.00"}


async def _cenario() -> Cenario:
    c = await criar_cenario([texto(RESPOSTA)], ganchos=replace(ganchos_padrao(), verificadores=()))
    # o estoque de teste: o Preto (4399) e o preco que o cliente viu; o Rosa (4199) e o mais barato
    fonte = c.amb.ctx.estoque._fonte  # type: ignore[attr-defined]
    fonte._itens[c.loja_id] = [
        item("IP15-128-CARO", "iPhone 15", 128, "Preto", 4399),
        item("IP15-128-ROSA", "iPhone 15", 128, "Rosa", 4199),
    ]
    await c.atendimento.salvar(
        c.loja_id, c.lead_id, replace(EstadoAtendimento(), preco_mostrado=MOSTRADO)
    )
    return c


async def test_achei_caro_depois_do_preco_a_resposta_traz_a_cor_mais_barata() -> None:
    c = await _cenario()
    await c.turno("achei caro")

    saida = c.canal.textos[0]
    assert "Na cor Rosa ele sai por" in saida and "à vista" in saida
    assert saida.endswith("Quer seguir com ele?")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.oferta_cor_barata_feita == ("iPhone 15|128GB|novo",)
    assert "cor_mais_barata_oferecida" in c.tipos_de_evento()


async def test_sem_desinteresse_a_resposta_sai_como_veio() -> None:
    c = await _cenario()
    await c.turno("qual o prazo de entrega?")
    assert c.canal.textos == [RESPOSTA]
