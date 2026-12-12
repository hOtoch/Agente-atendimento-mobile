"""Gancho `midia_nao_suportada` (spec 031, T2): video, localizacao ou contato com a IA atendendo
transfere ao vendedor sem chamar o LLM e o cliente recebe a frase fixa."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno
from app.application.agente.turno.midia_nao_suportada import MSG_MIDIA_NAO_SUPORTADA, processar
from app.application.config.modelos import PerfilLoja
from app.domain.midia import TipoNaoSuportado, marcador
from tests.unit.application.agente.apoio_processar import criar_cenario, texto

_CTX = ContextoTurno(
    loja_id=uuid4(),
    lead_id=uuid4(),
    conversa_id=uuid4(),
    perfil=PerfilLoja("Loja", "simpático", "", {}, ""),
    textos=(marcador(TipoNaoSuportado.VIDEO),),
    hoje=date(2026, 12, 12),
    agora=datetime(2026, 12, 12, 12, 0, tzinfo=UTC),
)


def test_frase_fixa_ao_cliente() -> None:
    assert MSG_MIDIA_NAO_SUPORTADA == "Vou chamar alguém da equipe pra ver isso com você."


@pytest.mark.parametrize(
    "tipo", [TipoNaoSuportado.VIDEO, TipoNaoSuportado.LOCALIZACAO, TipoNaoSuportado.CONTATO]
)
async def test_marcador_na_ultima_entrada_transfere_sem_llm(tipo: TipoNaoSuportado) -> None:
    ctx = replace(_CTX, textos=("oi", marcador(tipo)))
    r = await processar(ctx, EstadoAtendimento())
    assert r.forcar_handoff == "midia_nao_suportada"
    assert r.resposta_direta == MSG_MIDIA_NAO_SUPORTADA


@pytest.mark.parametrize("tipo", [TipoNaoSuportado.FIGURINHA, TipoNaoSuportado.REACAO])
async def test_figurinha_e_reacao_seguem_o_turno_normal(tipo: TipoNaoSuportado) -> None:
    r = await processar(replace(_CTX, textos=(marcador(tipo),)), EstadoAtendimento())
    assert r.forcar_handoff is None and r.resposta_direta is None


async def test_texto_comum_nao_faz_nada() -> None:
    estado = EstadoAtendimento()
    r = await processar(replace(_CTX, textos=("quero um iPhone",)), estado)
    assert r.forcar_handoff is None and r.resposta_direta is None and r.estado == estado


async def test_video_seguido_de_texto_na_mesma_janela_transfere() -> None:
    """Revisão do PR #466 (2026-12-12): o vídeo do aparelho seguido de "quanto vocês pagam nesse?"
    na mesma janela de 6 s não ia ao vendedor (o gancho só lia a última entrada). O PRD 031 pede
    a transferência em qualquer momento."""
    ctx = replace(_CTX, textos=(marcador(TipoNaoSuportado.VIDEO), "quanto vocês pagam nesse?"))
    r = await processar(ctx, EstadoAtendimento())
    assert r.forcar_handoff == "midia_nao_suportada"
    assert r.resposta_direta == MSG_MIDIA_NAO_SUPORTADA


async def test_figurinha_seguida_de_texto_nao_transfere() -> None:
    ctx = replace(_CTX, textos=(marcador(TipoNaoSuportado.FIGURINHA), "quero um iPhone"))
    r = await processar(ctx, EstadoAtendimento())
    assert r.forcar_handoff is None and r.resposta_direta is None


async def test_com_o_handoff_ja_pedido_nao_transfere_de_novo() -> None:
    r = await processar(_CTX, EstadoAtendimento(handoff_solicitado=True))
    assert r.forcar_handoff is None and r.resposta_direta is None


async def test_no_turno_o_cliente_recebe_a_frase_e_o_vendedor_assume_sem_chamar_o_llm() -> None:
    c = await criar_cenario([texto("Cliente mandou um vídeo.")])  # so o resumo do handoff
    c.cliente_diz_ao_vendedor(marcador(TipoNaoSuportado.VIDEO))  # mesma mensagem no painel
    await c.caso(c.conversa_id)

    assert c.canal.textos == [MSG_MIDIA_NAO_SUPORTADA]
    assert c.painel_repo.leads[c.lead_id].dono == "vendedor"
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.handoff_solicitado and estado.motivo_handoff == "midia_nao_suportada"
    resumo = await c.handoff.resumo_do_lead(c.loja_id, c.lead_id)
    assert resumo is not None
    assert resumo.motivo.startswith("O cliente mandou algo que a IA não consegue abrir (vídeo).")
    # o unico uso do LLM foi o resumo do handoff: nenhuma resposta ao cliente saiu dele
    assert len(c.llm.chamadas) == 1
    assert "resumo de um atendimento" in c.llm.chamadas[0].sistema[0]
