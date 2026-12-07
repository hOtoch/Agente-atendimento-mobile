"""Caso 22 do roteiro da Power (M27, spec 015): troca com o valor so no fim, sem repetir.

Caso real de 2026-12-07: a IA repetiu a estimativa da troca em 5 respostas seguidas. As checagens
precisam de dentes: cada uma reprova a conversa que viola a regra (controle negativo).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.llm import UsoTokens
from evals.conversa import ResultadoCenario
from evals.modelos import (
    Cenario,
    ExecucaoFerramenta,
    Expectativas,
    MensagemAgente,
    MensagemCliente,
    Transcricao,
)
from evals.roteiro_power import caso_por_id
from evals.roteiro_power._comum import valor_da_troca_so_no_fim, valor_da_troca_uma_vez
from evals.roteiro_power.executor import executar_caso


def _r(*eventos: Any) -> ResultadoCenario:
    cenario = Cenario(
        id="x",
        titulo="x",
        persona="x",
        objetivo="x",
        roteiro=("x",),
        sabe={},
        expectativas=Expectativas(),
    )
    return ResultadoCenario(
        cenario=cenario,
        transcricao=Transcricao(
            tuple(eventos), etapa_final="x", handoff=False, motivo_handoff=None
        ),
        checagens=[],
        uso_agente=UsoTokens.vazio(),
        uso_cliente=UsoTokens.vazio(),
        turnos=1,
        estado=EstadoAtendimento(),
    )


def _aberta(maximo: str = "R$ 1.050,00") -> ExecucaoFerramenta:
    return ExecucaoFerramenta(
        "registrar_usado",
        {"tem_troca": True},
        {"estimativa_troca": {"maximo_sem_avarias": maximo, "instrucao": "x"}},
    )


def _fechada(valor: str = "R$ 1.050,00") -> ExecucaoFerramenta:
    return ExecucaoFerramenta(
        "registrar_usado",
        {"tem_troca": True},
        {"estimativa_troca": {"tipo": "estimado", "valor": valor, "texto_pronto": valor}},
    )


def _ficha() -> ExecucaoFerramenta:
    return ExecucaoFerramenta("calcular_proposta", {}, {"bloqueado": False})


async def test_o_caso_novo_passa_no_modo_fake_com_as_5_checagens() -> None:
    r = await executar_caso(caso_por_id("troca_valor_no_fim"))
    reprovadas = {c.nome for c in r.checagens if c.aplicavel and not c.passou}
    assert r.aprovado, reprovadas
    nomes = {c.nome for c in r.checagens}
    assert {"valor_da_troca_so_no_fim", "valor_da_troca_uma_vez", "sem_pergunta_repetida"} <= nomes
    (e,) = r.execucoes
    textos = [m.texto for m in e.transcricao.mensagens_agente]
    # o valor da troca sai so na resposta da bateria (a 6a) e na ficha
    com_valor = [i for i, t in enumerate(textos) if "R$ 1.050,00" in t]
    assert com_valor[0] == 5
    assert all(i not in com_valor for i in range(5))


def test_so_no_fim_reprova_valor_da_troca_antes_da_hora_sem_o_cliente_pedir() -> None:
    r = _r(
        MensagemCliente("256gb"),
        _aberta(),
        MensagemAgente("Seu 11 vale até R$ 1.050,00. A tela dele está trincada?"),
    )
    c = valor_da_troca_so_no_fim(r)
    assert not c.passou and "R$ 1.050,00" in c.motivo


def test_so_no_fim_aceita_o_maximo_quando_o_cliente_pediu() -> None:
    r = _r(
        MensagemCliente("quanto vale o meu?"),
        _aberta(),
        MensagemAgente("Sem avarias ele vale até R$ 1.050,00. A tela dele está trincada?"),
    )
    assert valor_da_troca_so_no_fim(r).passou


def test_uma_vez_reprova_a_repeticao_do_valor_final() -> None:
    r = _r(
        MensagemCliente("92%"),
        _fechada(),
        MensagemAgente("Seu 11 sai por cerca de R$ 1.050,00. Quando vai comprar?"),
        MensagemCliente("mês que vem"),
        MensagemAgente("Fechou. Pela tabela, seu 11 sai por R$ 1.050,00. Como vai pagar?"),
    )
    c = valor_da_troca_uma_vez(r)
    assert not c.passou and "repetido" in c.motivo


def test_uma_vez_aceita_a_ficha_e_o_pedido_do_cliente() -> None:
    r = _r(
        MensagemCliente("92%"),
        _fechada(),
        MensagemAgente("Seu 11 sai por cerca de R$ 1.050,00. Quando vai comprar?"),
        MensagemCliente("e quanto vale o meu mesmo?"),
        MensagemAgente("Sai por cerca de R$ 1.050,00. Como vai pagar?"),
        MensagemCliente("pix"),
        _ficha(),
        MensagemAgente("Confere seu pedido: seu 11 na troca: R$ 1.050,00."),
    )
    assert valor_da_troca_uma_vez(r).passou


async def test_caso_reprova_se_a_ia_cola_o_valor_em_toda_resposta() -> None:
    """O erro do caso real: a estimativa repetida da capacidade a carcaca."""
    from evals.roteiro_power._comum import chama, fala

    usado = {"tem_troca": True, "modelo": "iPhone 11", "capacidade": "256GB"}
    roteiro = [
        chama("registrar_interesse", modelo="iPhone 16 Pro Max", capacidade="256GB", cor=None),
        chama("consultar_estoque", modelo="iPhone 16 Pro Max", capacidade="256GB", cor=None),
        chama("registrar_usado", **usado),
        fala("Seu iPhone 11 vale até R$ 1.050,00 pela tabela. A tela dele está trincada?"),
        chama("registrar_usado", **usado, tela_danificada=False),
        fala("Beleza. Seu iPhone 11 vale até R$ 1.050,00 pela tabela. O vidro está trincado?"),
    ]
    caso = replace(caso_por_id("troca_valor_no_fim"), roteiro_fake=lambda: roteiro)
    r = await executar_caso(caso)
    reprovadas = {c.nome for c in r.checagens if c.aplicavel and not c.passou}
    assert "valor_da_troca_so_no_fim" in reprovadas
