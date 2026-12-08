"""A frase de retorno da IA (M21, #222) sai na 1a resposta depois do retorno e so nela."""

from __future__ import annotations

from app.adapters.outbound.llm.fake import RespostaRoteirizada, Roteiro
from app.application.agente.estado import EstadoAtendimento
from app.application.llm import MensagemLLM

from .apoio_processar import Cenario, criar_cenario, texto

FRASE = "O vendedor está ocupado agora; enquanto isso eu sigo com você."
ENVIADA = "O vendedor está ocupado agora. Enquanto isso eu sigo com você."  # a limpeza troca o ";"


async def _com_frase(roteiro: list[Roteiro]) -> Cenario:
    c = await criar_cenario(roteiro)
    await c.atendimento.salvar(
        c.loja_id, c.lead_id, EstadoAtendimento(ia_retornou=True, frase_retorno=FRASE)
    )
    return c


async def test_a_primeira_resposta_traz_a_frase_e_a_segunda_nao() -> None:
    c = await _com_frase([texto("Claro! Qual modelo?"), texto("Temos sim. Quer ver?")])

    await c.turno("oi, tem iphone 16?")
    await c.turno("quero o 16")

    assert c.canal.textos == [f"{ENVIADA}\n\nClaro! Qual modelo?", "Temos sim. Quer ver?"]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.frase_retorno is None
    assert estado.ia_retornou is True


async def test_resposta_descartada_mantem_a_frase_para_a_proxima_rodada() -> None:
    caixa: dict[str, Cenario] = {}

    def chega(_: list[MensagemLLM]) -> RespostaRoteirizada:
        caixa["c"].cliente_diz("e aceita pix?")
        return RespostaRoteirizada(texto="Temos o iPhone 16.")

    c = await _com_frase([chega, texto("Aceitamos pix, sim. Quer ver?")])
    caixa["c"] = c

    await c.turno("oi, tem iphone 16?")

    assert c.canal.textos == []  # descartada: nada saiu
    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).frase_retorno == FRASE

    await c.caso(c.conversa_id)

    assert c.canal.textos == [f"{ENVIADA}\n\nAceitamos pix, sim. Quer ver?"]
    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).frase_retorno is None
