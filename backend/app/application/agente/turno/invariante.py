"""Garantia de que toda rodada responde ao cliente (invariante do M13, #98).

Roda no fim da rodada (a rodada com resposta descartada de proposito nao chama a garantia: a
proxima responde a tudo junto). Duas regras, com texto NOSSO, sem LLM:

- a rodada que terminou sem texto para o cliente (resposta vazia, excecao nao prevista) manda a
  mensagem padrao;
- a rodada que terminou em transferencia (`handoff_solicitado`, qualquer motivo) sempre avisa o
  cliente: se o texto da rodada nao avisou, vai o aviso fixo do motivo. Nunca dois avisos.

O `ProcessarConversa` grava o evento `sem_resposta` (com `motivo_sem_resposta`) sempre que a
garantia envia algo.
"""

from __future__ import annotations

from app.application.agente.emoji_saida import sem_emoji_se_proibido
from app.application.agente.turno.tipos import ContextoTurno, ResumoRodada
from app.domain.metricas import MotivoHandoff, classificar_motivo_handoff
from app.domain.pedido_atendente import avisa_transferencia

MENSAGEM_PADRAO = (
    "Desculpe, tive um probleminha para responder agora. Pode mandar de novo, por favor?"
)

_AVISO_POR_MOTIVO: dict[MotivoHandoff, str] = {
    MotivoHandoff.PEDIDO_CLIENTE: (
        "Claro! Já chamei um vendedor da loja para continuar o atendimento com você por aqui. "
        "Ele te responde em instantes 🙂"
    ),
    MotivoHandoff.ACORDO_FECHADO: (
        "Combinado! Um vendedor da loja vai continuar o atendimento com você em instantes "
        "para finalizar tudo 🙂"
    ),
    MotivoHandoff.FALHA_TECNICA: (
        "Tive um problema aqui, mas já chamei um vendedor da loja para continuar o atendimento "
        "com você por aqui 🙂"
    ),
    MotivoHandoff.NEGOCIACAO: (
        "Isso quem resolve é um vendedor da loja. Já chamei ele para continuar essa conversa "
        "com você por aqui, em instantes 🙂"
    ),
    MotivoHandoff.OUTROS: (
        "Vou chamar um vendedor da loja para continuar o atendimento com você por aqui, "
        "em instantes 🙂"
    ),
}


def aviso_de_handoff(motivo: str | None) -> str:
    """Aviso fixo de transferencia para o motivo (categoria do `classificar_motivo_handoff`)."""
    categoria = classificar_motivo_handoff(motivo) if motivo else MotivoHandoff.OUTROS
    return _AVISO_POR_MOTIVO[categoria]


def _sem_texto(resumo: ResumoRodada) -> bool:
    return not (resumo.texto_final or "").strip()


def motivo_sem_resposta(resumo: ResumoRodada) -> str:
    """Por que a rodada precisou da garantia (vai no evento `sem_resposta`)."""
    if resumo.handoff_solicitado:
        return "handoff_sem_texto" if _sem_texto(resumo) else "handoff_sem_aviso"
    if resumo.erro is not None:
        return "excecao"
    return "texto_vazio"


async def garantir(ctx: ContextoTurno, resumo: ResumoRodada) -> str | None:
    """O texto a enviar ao cliente para fechar a rodada, ou None se ela ja o atendeu.

    Roda depois dos ganchos de saida, entao o "emojis: nenhum" do perfil e aplicado aqui tambem.
    """
    texto = _texto_da_garantia(resumo)
    return None if texto is None else sem_emoji_se_proibido(texto, ctx.voz)


def _texto_da_garantia(resumo: ResumoRodada) -> str | None:
    if resumo.handoff_solicitado:
        if _sem_texto(resumo) or not avisa_transferencia(resumo.texto_final or ""):
            return aviso_de_handoff(resumo.motivo_handoff)
        return None
    if _sem_texto(resumo):
        return MENSAGEM_PADRAO
    return None
