"""Turno que estoura o tempo e transferencia por falha (spec 031, SCRUM-172).

Caso real que motivou (2026-12-12): o arq cortava o turno que passava de 5 min com
`CancelledError` e a mensagem do cliente, ja dada como lida, ficava sem resposta. Agora o turno
tem um tempo-limite proprio, menor que o do job, e levanta um erro comum.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import FakeLLM
from app.application.agente.processar_conversa import (
    TURNO_TIMEOUT_S,
    TurnoEstourou,
)
from app.application.llm import RespostaLLM
from app.domain.metricas import MOTIVO_TURNO_FALHOU
from app.domain.resiliencia import MSG_TURNO_FALHOU

from .apoio_processar import criar_cenario, texto


class _LLMLento(FakeLLM):
    async def responder(self, *args: Any, **kwargs: Any) -> RespostaLLM:
        await asyncio.sleep(5)
        return await super().responder(*args, **kwargs)


def test_tempo_limite_do_turno_e_menor_que_o_do_job_do_arq() -> None:
    assert TURNO_TIMEOUT_S == 240
    assert TURNO_TIMEOUT_S < 300  # `job_timeout` do worker


async def test_turno_que_passa_do_tempo_levanta_erro_comum() -> None:
    c = await criar_cenario([texto("nunca chega")], llm_cls=_LLMLento, turno_timeout_s=0.05)
    c.cliente_diz("oi")
    with pytest.raises(TurnoEstourou) as exc:
        await c.caso(c.conversa_id)
    assert isinstance(exc.value, TimeoutError)  # o agendamento le como causa "tempo"
    assert c.canal.textos == []


async def test_turno_dentro_do_tempo_nao_e_afetado() -> None:
    c = await criar_cenario([texto("Oi! Como posso ajudar?")], turno_timeout_s=5.0)
    await c.turno("oi")
    assert c.canal.textos == ["Oi! Como posso ajudar?"]


async def test_cancelamento_de_fora_nao_vira_estouro() -> None:
    c = await criar_cenario([texto("nunca chega")], llm_cls=_LLMLento, turno_timeout_s=30.0)
    c.cliente_diz("oi")
    tarefa = asyncio.create_task(c.caso(c.conversa_id))
    await asyncio.sleep(0.05)
    tarefa.cancel()
    with pytest.raises(asyncio.CancelledError):
        await tarefa


async def test_transferir_por_falha_avisa_o_cliente_e_chama_o_vendedor() -> None:
    c = await criar_cenario([texto("Cliente sem resposta da IA.")])  # resumo do handoff
    c.cliente_diz("oi, quero um iphone")
    await c.caso.transferir_por_falha(c.conversa_id)

    assert c.canal.textos == [MSG_TURNO_FALHOU]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.handoff_solicitado and estado.motivo_handoff == MOTIVO_TURNO_FALHOU
    resumo = await c.handoff.resumo_do_lead(c.loja_id, c.lead_id)
    assert resumo is not None and "duas tentativas" in resumo.motivo  # texto ao vendedor
    assert c.painel_repo.leads[c.lead_id].dono == "vendedor"  # equipe avisada, IA em silencio
    assert "handoff" in c.tipos_de_evento()


async def test_transferir_por_falha_nao_mexe_em_conversa_que_ja_e_do_vendedor() -> None:
    c = await criar_cenario([], dono="vendedor")
    c.cliente_diz("oi")
    await c.caso.transferir_por_falha(c.conversa_id)
    assert c.canal.textos == []
    assert c.tipos_de_evento() == []
