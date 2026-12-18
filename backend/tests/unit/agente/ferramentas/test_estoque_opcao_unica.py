"""Opcao unica oferecida em vez de confirmada sozinha (spec 059, EQ-460).

Caso real do dono (2026-12-17, teste local): o cliente disse "quero um iphone 17 pro max", sem
capacidade nem cor. O estoque tinha uma unica opcao (256GB Azul intenso, novo); o
`consultar_estoque` gravou o sku confirmado e devolveu `confirmado: true` ("o cliente ja fica com
ela"). A IA elogiou "a escolha" e passou para a data, mas o cliente nunca escolheu. O certo:
oferecer ("No momento so tenho o ... serve pra voce?") e confirmar so quando ele aceitar
(`confirmar_item`).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import estoque
from app.application.agente.ferramentas._comum import _Saida
from app.application.config.modelos import LinhaEstoqueLocal
from app.domain.perfil_atendimento import Ritmo
from app.domain.proximo_passo import Passo
from tests.unit.application.agente.apoio_ferramentas import Ambiente, criar_ambiente, item

VAZIO = EstadoAtendimento()

# o estoque do dono no caso real: uma unica opcao do modelo
ESTOQUE_DO_CASO = [item("IP17PM-256-AZUL", "iPhone 17 Pro Max", 256, "Azul intenso", 10990)]


async def _ambiente(itens: list[Any]) -> Ambiente:
    amb = await criar_ambiente(itens)
    linhas = [
        LinhaEstoqueLocal(
            i.sku, i.modelo, i.capacidade, i.cor or "", i.condicao, i.preco_pix, i.quantidade, None
        )
        for i in itens
    ]
    await amb.casos.estoque.substituir(amb.loja_id, linhas)
    return amb


async def _consultar(
    amb: Ambiente, entrada: dict[str, Any], estado: EstadoAtendimento = VAZIO, **ctx: Any
) -> _Saida:
    f = next(f for f in estoque.FERRAMENTAS if f.definicao.nome == "consultar_estoque")
    return await f.handler(entrada, estado, replace(amb.ctx, **ctx))


def _entrada(**campos: Any) -> dict[str, Any]:
    return {"modelo": "iPhone 17 Pro Max", "capacidade": None, "cor": None, **campos}


async def test_caso_real_2026_12_17_oferece_sem_confirmar() -> None:
    """O cliente so disse o modelo: a unica opcao e oferecida, nao confirmada nem elogiada."""
    amb = await _ambiente(ESTOQUE_DO_CASO)
    saida = await _consultar(amb, _entrada())
    c = saida.conteudo
    assert c["confirmado"] is False
    assert c["etapa"] == "opcao_unica"
    assert "sku_confirmado" not in c
    assert c["opcao"]["sku"] == "IP17PM-256-AZUL"
    assert c["opcao"]["capacidade"] == "256GB"
    assert c["opcao"]["condicao"] == "novo"
    interesse = saida.estado.ficha.interesse
    assert interesse.sku_estoque_confirmado is None
    assert interesse.capacidade is None
    assert interesse.cor is None
    assert saida.estado.elogiado is None or saida.estado.elogiado != ("IP17PM-256-AZUL",)
    assert saida.passo is not None and saida.passo.passo is Passo.ACEITA_OPCAO_UNICA
    assert saida.passo.detalhe["sku"] == "IP17PM-256-AZUL"
    assert "256GB" in saida.passo.detalhe["opcao"]


async def test_aceite_por_confirmar_item_grava_elogio() -> None:
    amb = await _ambiente(ESTOQUE_DO_CASO)
    oferta = await _consultar(amb, _entrada())
    r = await amb.rodar("confirmar_item", {"sku": "IP17PM-256-AZUL"}, oferta.estado)
    interesse = r.estado.ficha.interesse
    assert interesse.sku_estoque_confirmado == "IP17PM-256-AZUL"
    assert interesse.capacidade is not None and interesse.cor is not None
    assert r.estado.elogiado is not None


async def test_tudo_dito_confirma_direto() -> None:
    """Capacidade, condicao e cor ditas e iguais as da unica opcao: confirma como antes."""
    amb = await _ambiente(ESTOQUE_DO_CASO)
    saida = await _consultar(amb, _entrada(capacidade="256GB", cor="Azul intenso", condicao="novo"))
    c = saida.conteudo
    assert c["confirmado"] is True
    assert c["sku_confirmado"] == "IP17PM-256-AZUL"
    assert saida.estado.ficha.interesse.sku_estoque_confirmado == "IP17PM-256-AZUL"


async def test_so_a_capacidade_dita_ainda_oferece() -> None:
    amb = await _ambiente(ESTOQUE_DO_CASO)
    saida = await _consultar(amb, _entrada(capacidade="256GB"))
    assert saida.conteudo["etapa"] == "opcao_unica"
    assert saida.conteudo["confirmado"] is False
    interesse = saida.estado.ficha.interesse
    assert interesse.sku_estoque_confirmado is None
    assert interesse.capacidade is not None  # ele disse a capacidade: fica na ficha
    assert interesse.cor is None


async def test_ja_confirmado_na_ficha_continua_confirmado() -> None:
    """Se ele ja aceitou (o sku esta confirmado), a consulta de novo nao volta a oferecer."""
    amb = await _ambiente(ESTOQUE_DO_CASO)
    oferta = await _consultar(amb, _entrada())
    aceito = await amb.rodar("confirmar_item", {"sku": "IP17PM-256-AZUL"}, oferta.estado)
    saida = await _consultar(amb, _entrada(), aceito.estado)
    assert saida.conteudo["confirmado"] is True
    assert saida.estado.ficha.interesse.sku_estoque_confirmado == "IP17PM-256-AZUL"


async def test_mensagem_da_oferta_e_da_recusa() -> None:
    """A mensagem manda oferecer sem elogio, confirmar_item no aceite e, na recusa, descobrir o que
    ele queria diferente (ou oferecer um modelo parecido)."""
    amb = await _ambiente(ESTOQUE_DO_CASO)
    mensagem = (await _consultar(amb, _entrada())).conteudo["mensagem"]
    assert "ainda não escolheu" in mensagem
    assert "elogi" in mensagem
    assert "confirmar_item" in mensagem
    assert "IP17PM-256-AZUL" in mensagem
    assert "o que ele queria diferente" in mensagem
    assert "modelo parecido" in mensagem


async def test_ritmo_consultivo_pergunta_o_uso_antes_da_oferta() -> None:
    amb = await _ambiente(ESTOQUE_DO_CASO)
    saida = await _consultar(amb, _entrada(), ritmo=Ritmo.CONSULTIVO)
    assert saida.passo is not None and saida.passo.passo is Passo.USO
    assert saida.conteudo["confirmado"] is False
    assert saida.estado.ficha.interesse.sku_estoque_confirmado is None
