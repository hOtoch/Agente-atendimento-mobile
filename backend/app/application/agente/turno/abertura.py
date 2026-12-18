"""Abertura da conversa no turno (spec 056): a primeira resposta e o texto fixo do codigo.

Roda por ultimo entre os ganchos de entrada e so age quando a IA ainda nao respondeu nada na
conversa (`ultima_resposta_ia` vazia). O texto vem de `domain/abertura.texto_da_abertura`:
saudacao da hora local da loja, apresentacao (atendente e papel do perfil da loja) e, sem nome,
a pergunta "Como posso te chamar?".

- Sem nome do cliente: a abertura e a `resposta_direta` (o LLM nao e chamado) e o estado sai com
  `nome_perguntado` e `ultima_resposta_ia`. O que o cliente escreveu fica em
  `pedido_antes_do_nome` (EQ-435): a abertura nao registra nada na ficha, e o turno seguinte (o 1o
  com LLM) recebe uma nota com esse texto e o objetivo do modelo o cita, para a IA registrar o
  pedido em vez de perguntar de novo. O campo cai quando a resposta desse turno sai.
- Com nome (o do perfil do WhatsApp, posto pelo `registro`): a abertura vai em `mensagem_antes`,
  enviada antes da resposta do LLM, que sai depois numa mensagem separada, com a nota para a IA
  nao se apresentar de novo. `ultima_resposta_ia` tambem leva o texto: se a resposta do LLM for
  descartada, a rodada seguinte nao abre de novo.

Emoji: so quando a loja usa emoji, ou seja, o perfil de atendimento tem emojis "poucos" ou
"bastante". "Nenhum", ou sem perfil (o padrao da Power, sem emoji), sai sem.

O `_rodar_antes` do turno ignora este resultado quando um gancho anterior forcou o handoff
(pedido de atendente): a parada vence a abertura.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Final

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.processar_conversa import hora_local
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada
from app.domain.abertura import pedido_alem_do_cumprimento, texto_da_abertura
from app.domain.perfil_atendimento import PerfilAtendimento, UsoEmoji
from app.domain.relogio_turno import saudacao

EVENTO_ABERTURA: Final = "abertura_enviada"

NOTA_JA_SE_APRESENTOU: Final = (
    "Você já se apresentou numa mensagem separada; não cumprimente nem se apresente de novo."
)


def _nota_do_pedido(pedido: str) -> str:
    return (
        f"Antes de dizer o nome, o cliente escreveu: «{pedido}». Registre o que ele pediu com "
        "as ferramentas e responda a isso."
    )


def _loja_usa_emoji(voz: PerfilAtendimento | None) -> bool:
    return voz is not None and voz.respostas.emoji is not UsoEmoji.NENHUM


async def processar(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    if (estado.ultima_resposta_ia or "").strip():
        if estado.pedido_antes_do_nome:
            # EQ-435: a 1a mensagem foi respondida so pela abertura; a IA ainda nao a viu
            return ResultadoEntrada(
                estado=estado, notas=(_nota_do_pedido(estado.pedido_antes_do_nome),)
            )
        return ResultadoEntrada(estado=estado)
    nome = (estado.nome_cliente or "").strip() or None
    texto = texto_da_abertura(
        saudacao=saudacao(hora_local(ctx.agora)),
        loja=ctx.perfil.nome_exibicao,
        atendente=ctx.perfil.nome_atendente,
        papel=ctx.perfil.papel_atendente,
        nome_cliente=nome,
        com_emoji=_loja_usa_emoji(ctx.voz),
    )
    if nome is None:
        return ResultadoEntrada(
            estado=replace(
                estado,
                nome_perguntado=True,
                ultima_resposta_ia=texto,
                pedido_antes_do_nome=pedido_alem_do_cumprimento(ctx.textos),
            ),
            resposta_direta=texto,
            eventos=((EVENTO_ABERTURA, {"com_nome": False}),),
        )
    return ResultadoEntrada(
        estado=replace(estado, ultima_resposta_ia=texto),
        notas=(NOTA_JA_SE_APRESENTOU,),
        mensagem_antes=texto,
        eventos=((EVENTO_ABERTURA, {"com_nome": True}),),
    )
