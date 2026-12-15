"""Trava de liberacao no turno: loja nao liberada nao chama o LLM nem o canal (exceto simulador)."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.application.canal import Canal
from app.application.onboarding import (
    GuardaLiberacao,
    SessoesSimuladorEmMemoria,
    SituacaoLojasEmMemoria,
)
from app.domain.horario_ia import EVENTO_IA_CALADA
from app.domain.onboarding import SituacaoAgente

from .apoio_processar import Cenario, criar_cenario, texto

SESSAO = "sessao-1"  # o contato da conversa (webchat) do cenario
NAO_LIBERADAS = [s for s in SituacaoAgente if s is not SituacaoAgente.LIBERADO]


async def _cenario(
    situacao: SituacaoAgente, *, simulador: bool = False
) -> tuple[Cenario, SituacaoLojasEmMemoria]:
    c = await criar_cenario([texto("Oi! Como posso ajudar?"), texto("Segunda resposta.")])
    situacoes = SituacaoLojasEmMemoria()
    situacoes.adicionar(c.loja_id, "Loja", "d@x.com", situacao)
    sessoes = SessoesSimuladorEmMemoria()
    if simulador:
        await sessoes.registrar(c.loja_id, SESSAO)
    c.caso._guarda = GuardaLiberacao(situacoes, sessoes)
    return c, situacoes


async def _sem_novas(c: Cenario) -> bool:
    cursor = await c.transcricao.consumido_ate(c.conversa_id)
    return await c.conversas.entradas_novas(c.conversa_id, cursor) == []


@pytest.mark.parametrize("situacao", NAO_LIBERADAS)
async def test_loja_nao_liberada_nao_chama_llm_nem_canal_e_consome_as_entradas(
    situacao: SituacaoAgente,
) -> None:
    c, _ = await _cenario(situacao)
    await c.turno("oi")
    assert c.llm.chamadas == []
    assert c.canal.enviadas == []
    assert await _sem_novas(c)


async def test_mensagem_de_whatsapp_em_loja_aguardando_liberacao_fica_calada() -> None:
    c, _ = await _cenario(SituacaoAgente.AGUARDANDO_LIBERACAO)
    conversa_wpp = c.conversas.criar_conversa(
        loja_id=c.loja_id, lead_id=uuid4(), canal=Canal.WHATSAPP, contato="5511999990000"
    )
    c.conversas.adicionar_entrada(conversa_wpp, "oi, tem iphone?")
    await c.caso(conversa_wpp)
    assert c.llm.chamadas == []
    assert c.canal.enviadas == []


async def test_sessao_do_simulador_responde_mesmo_sem_liberacao() -> None:
    c, _ = await _cenario(SituacaoAgente.AGUARDANDO_LIBERACAO, simulador=True)
    await c.turno("oi")
    assert c.canal.textos == ["Oi! Como posso ajudar?"]


async def test_webchat_fora_do_simulador_fica_calado() -> None:
    c, _ = await _cenario(SituacaoAgente.AGUARDANDO_ONBOARDING, simulador=False)
    await c.turno("oi")
    assert c.canal.enviadas == []


async def test_loja_liberada_responde_normalmente() -> None:
    c, _ = await _cenario(SituacaoAgente.LIBERADO)
    await c.turno("oi")
    assert c.canal.textos == ["Oi! Como posso ajudar?"]


async def test_liberar_depois_so_responde_a_mensagem_seguinte() -> None:
    c, situacoes = await _cenario(SituacaoAgente.AGUARDANDO_LIBERACAO)
    await c.turno("oi, tem iphone?")  # calada: consumida
    await situacoes.definir(c.loja_id, SituacaoAgente.LIBERADO)
    assert c.canal.enviadas == []

    await c.turno("e ai?")
    assert c.canal.textos == ["Oi! Como posso ajudar?"]
    # o LLM so respondeu a uma rodada, nao reprocessou a mensagem antiga como entrada nova
    assert len(c.canal.enviadas) == 1


async def test_sem_guarda_o_comportamento_e_o_de_hoje() -> None:
    c = await criar_cenario([texto("Oi, tudo bem?")])
    await c.turno("oi")
    assert c.canal.textos == ["Oi, tudo bem?"]


@pytest.mark.parametrize("situacao", NAO_LIBERADAS)
async def test_ia_calada_grava_o_evento_com_a_ultima_entrada_consumida(
    situacao: SituacaoAgente,
) -> None:
    """Revisao do PR #482, 2026-12-15: ao religar, a varredura respondia a mensagem das 14h50.

    Calada por `NAO_LIBERADA` (pausa do dono, suspensao, aguardando liberacao), o turno grava
    `ia_calada` com o `mensagem_id` da ultima entrada consumida; e por esse evento que a varredura
    de mensagens sem resposta sabe que aquela mensagem nao e dela.
    """
    c, _ = await _cenario(situacao)
    c.cliente_diz("oi")
    ultima = c.conversas.adicionar_entrada(c.conversa_id, "tem iphone?")
    await c.caso(c.conversa_id)

    calada = [e for e in c.eventos.registrados if e.tipo == EVENTO_IA_CALADA]
    assert [e.payload for e in calada] == [{"mensagem_id": str(ultima.id)}]
    assert calada[0].lead_id == c.lead_id


async def test_ia_atendendo_nao_grava_ia_calada() -> None:
    c, _ = await _cenario(SituacaoAgente.LIBERADO)
    await c.turno("oi")
    assert EVENTO_IA_CALADA not in c.tipos_de_evento()


async def test_conversa_com_o_vendedor_nao_grava_ia_calada() -> None:
    c = await criar_cenario([texto("Oi!")], dono="vendedor")
    situacoes = SituacaoLojasEmMemoria()
    situacoes.adicionar(c.loja_id, "Loja", "d@x.com", SituacaoAgente.AGUARDANDO_LIBERACAO)
    c.caso._guarda = GuardaLiberacao(situacoes, SessoesSimuladorEmMemoria())
    await c.turno("oi")
    assert EVENTO_IA_CALADA not in c.tipos_de_evento()
