"""Turno inteiro (spec 054): ameaca sem o desconto da IA passa ao vendedor de verdade.

Caso da rodada 4 (2026-12-09): "se nao der desconto eu vou embora" com o preco do iPhone ja
mostrado e a IA respondendo com outra pergunta de cadastro. Antes o codigo escrevia a
contraproposta; agora, se a IA nao chama o desconto, o texto vira o aviso fixo de passagem e a
conversa vai de fato ao vendedor (dono da conversa muda, a IA fica em silencio).
"""

from __future__ import annotations

from dataclasses import replace

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.invariante import aviso_de_handoff
from app.domain.metricas import MOTIVO_NEGOCIACAO

from .apoio_processar import Cenario, chamada, criar_cenario, texto

AMEACA = "se nao der desconto eu vou embora"
MOSTRADO = {"sku": "IP16-128-PRETO", "preco_pix": "4830.00"}
PERGUNTA_DE_CADASTRO = "Para quando você pensa em comprar o aparelho?"


async def _cenario(*respostas: RespostaRoteirizada) -> Cenario:
    c = await criar_cenario(list(respostas))
    await c.atendimento.salvar(
        c.loja_id, c.lead_id, replace(EstadoAtendimento(), preco_mostrado=MOSTRADO)
    )
    return c


async def test_ameaca_sem_desconto_envia_o_aviso_fixo_e_chama_o_vendedor() -> None:
    # 2a resposta: o resumo do handoff (gerado pelo LLM ao passar a conversa)
    c = await _cenario(texto(PERGUNTA_DE_CADASTRO), texto("Cliente ameacou ir embora."))

    await c.turno(AMEACA)

    assert c.canal.textos == [aviso_de_handoff(MOTIVO_NEGOCIACAO)]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.handoff_solicitado and estado.motivo_handoff == "negociacao"
    lead = c.painel_repo.leads[c.lead_id]
    assert lead.dono == "vendedor"  # o vendedor foi chamado de verdade
    tipos = c.tipos_de_evento()
    assert "contraproposta_acrescentada" in tipos and "handoff" in tipos
    # a IA fica em silencio dali em diante
    chamadas_antes = len(c.llm.chamadas)
    await c.turno("alguem ai?")
    assert len(c.llm.chamadas) == chamadas_antes


async def test_com_liberar_desconto_da_ia_o_gancho_da_ameaca_nao_age() -> None:
    c = await _cenario(
        RespostaRoteirizada(
            chamadas=[
                chamada(
                    "t1",
                    "liberar_desconto",
                    {"pedido": "mais_desconto", "motivo": "ameacou ir embora"},
                )
            ]
        ),
        texto("Consigo um valor melhor pra você. Fechamos?"),
    )

    await c.turno(AMEACA)

    # o texto da rodada e o da IA/ferramenta (nao o aviso de passagem): o gancho da ameaca nao age
    assert c.canal.textos != [aviso_de_handoff(MOTIVO_NEGOCIACAO)]
    assert c.painel_repo.leads[c.lead_id].dono != "vendedor"
    assert "contraproposta_acrescentada" not in c.tipos_de_evento()
