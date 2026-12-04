"""O "nunca emoji" do perfil de atendimento vale para TODO texto que sai ao cliente (#180).

O turno da conversa filtra o texto da LLM no gancho `validacao_saida`; aqui ficam os pedacos
para os textos que nao passam por ele: avisos e mensagens prontas do codigo (garantia, espera,
pedido de texto, vigia) e o follow-up. A remocao em si e `texto_resposta.sem_emoji`.
"""

from __future__ import annotations

import logging
from uuid import UUID

from app.application.agente.texto_resposta import sem_emoji
from app.application.perfil_atendimento.portas import LeitorPerfilAtivo
from app.domain.perfil_atendimento import PerfilAtendimento, UsoEmoji

log = logging.getLogger(__name__)


def perfil_proibe_emoji(voz: PerfilAtendimento | None) -> bool:
    """O perfil em vigor diz "emojis: nenhum". Sem perfil vale o padrao (nada muda)."""
    return voz is not None and voz.respostas.emoji is UsoEmoji.NENHUM


def sem_emoji_se_proibido(texto: str, voz: PerfilAtendimento | None) -> str:
    """O texto sem emoji quando o perfil proibe; igual ao de entrada nos demais casos."""
    return sem_emoji(texto) if perfil_proibe_emoji(voz) else texto


async def ler_voz(leitor: LeitorPerfilAtivo | None, loja_id: UUID) -> PerfilAtendimento | None:
    """O perfil em vigor da loja; sem leitor ou se a leitura falhar vale o padrao (None):
    o estilo da loja nunca derruba o envio."""
    if leitor is None:
        return None
    try:
        return await leitor.perfil_ativo(loja_id)
    except Exception:
        log.exception("falha ao ler o perfil de atendimento da loja %s", loja_id)
        return None
