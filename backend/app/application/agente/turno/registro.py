"""Registro do cliente: tom, emoji, vocativo, nome, tratamento e perfil a cada turno (#100).

Roda antes do LLM. O CODIGO detecta o registro do que o cliente escreveu (com histerese) e grava
no estado; a instrucao concreta vai nas `notas` da mensagem de estado, nunca no prefixo estavel do
sistema (cache). O nome, o tratamento e o perfil sao gravados pela ferramenta `registrar_cliente`.
"""

from __future__ import annotations

from dataclasses import replace

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.processar_conversa import PREFIXO_AUDIO_TRANSCRITO
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada
from app.domain.cores import cores_da_fala
from app.domain.estilo import EstiloLoja, EstiloTurno, estilo_do_turno, linha_de_estilo
from app.domain.nome_cliente import primeiro_nome_do_perfil
from app.domain.perfil_atendimento import PerfilAtendimento
from app.domain.registro import (
    PerfilCliente,
    Registro,
    VocativoDaResposta,
    detectar_registro,
    instrucao_perfil,
    usa_emoji,
    vocativo,
    vocativo_da_resposta,
)

NOTA_PERGUNTAR_NOME = (
    "Pergunte como pode chamar o cliente (uma vez só, curto, ex.: 'Como posso te chamar?'); "
    "não tem o nome dele."
)


INSTRUCAO_NOME = (
    "Chame o cliente por esse nome, sem repetir em toda mensagem; se ele disser outro nome, "
    "registrar_cliente e use o que ele disse."
)


def _sem_prefixo(texto: str) -> str:
    texto = texto.strip()
    if texto.startswith(PREFIXO_AUDIO_TRANSCRITO):
        texto = texto[len(PREFIXO_AUDIO_TRANSCRITO) :]
    return texto.strip()


def _como_registro(valor: str | None) -> Registro | None:
    try:
        return None if valor is None else Registro(valor)
    except ValueError:
        return None


def _como_perfil(valor: str | None) -> PerfilCliente | None:
    try:
        return None if valor is None else PerfilCliente(valor)
    except ValueError:
        return None


def _estilo_da_loja(voz: PerfilAtendimento | None) -> EstiloLoja | None:
    if voz is None:
        return None
    r = voz.respostas
    return EstiloLoja(tom=r.tom, emoji=r.emoji, rapport=r.rapport)


def _estilo(estado: EstadoAtendimento, loja: EstiloLoja | None) -> EstiloTurno | None:
    return estilo_do_turno(_como_registro(estado.registro_cliente), estado.cliente_usa_emoji, loja)


def _notas(
    estado: EstadoAtendimento,
    indice_resposta: int,
    estilo: EstiloTurno | None,
    loja: EstiloLoja | None,
    *,
    pergunta_o_nome: bool = False,
) -> tuple[str, ...]:
    """`indice_resposta`: quantas respostas da IA ja houve desde que o vocativo foi detectado."""
    notas: list[str] = []
    if estilo is not None:
        vocativo_da_vez = (
            VocativoDaResposta(vocativo_da_resposta(estado.vocativo_cliente, indice_resposta))
            if estilo.espelha_vocativo and estado.vocativo_cliente is not None
            else None
        )
        notas.append(
            linha_de_estilo(
                estilo, loja=loja, tratamento=estado.tratamento, vocativo=vocativo_da_vez
            )
        )
    if estado.nome_cliente:
        notas.append(f"Nome do cliente: {estado.nome_cliente}.")
        notas.append(INSTRUCAO_NOME)
    elif pergunta_o_nome:
        notas.append(NOTA_PERGUNTAR_NOME)
    if estilo is None:
        return tuple(notas)
    perfil = instrucao_perfil(_como_perfil(estado.perfil_cliente))
    if perfil:
        notas.append(perfil)
    return tuple(notas)


def _cores_recusadas(atuais: tuple[str, ...], textos: list[str]) -> tuple[str, ...]:
    """As cores que o cliente recusou ("nada de preto") valem a conversa toda; ele pedir a cor de
    novo ("pode ser preto") a tira da lista. As falas entram em ordem."""
    recusadas = list(atuais)
    for t in textos:
        da_fala = cores_da_fala(t)
        recusadas = [c for c in recusadas if c not in da_fala.pedidas]
        recusadas.extend(c for c in da_fala.recusadas if c not in recusadas)
    return tuple(recusadas)


async def processar(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    textos = [t for t in (_sem_prefixo(t) for t in ctx.textos) if t]
    registro = _como_registro(estado.registro_cliente)
    for t in textos:
        registro = detectar_registro(t, registro)
    novo = estado
    if novo.nome_cliente is None:
        do_perfil = primeiro_nome_do_perfil(ctx.nome_perfil)
        if do_perfil is not None:
            novo = replace(novo, nome_cliente=do_perfil)
    # sem nome valido, a IA pergunta uma vez: a flag vai para o estado junto com a nota
    pergunta_o_nome = novo.nome_cliente is None and not novo.nome_perguntado
    if pergunta_o_nome:
        novo = replace(novo, nome_perguntado=True)
    if textos:
        vocativo_novo = next((v for t in reversed(textos) if (v := vocativo(t))), None)
        trocou = vocativo_novo is not None and vocativo_novo != estado.vocativo_cliente
        respostas = 0 if trocou else estado.respostas_com_vocativo
        novo = replace(
            novo,
            registro_cliente=None if registro is None else registro.value,
            mensagens_cliente=estado.mensagens_cliente + len(textos),
            cliente_usa_emoji=estado.cliente_usa_emoji or any(usa_emoji(t) for t in textos),
            vocativo_cliente=vocativo_novo or estado.vocativo_cliente,
            respostas_com_vocativo=respostas,
            cores_recusadas=_cores_recusadas(estado.cores_recusadas, textos),
        )
    loja = _estilo_da_loja(ctx.voz)
    estilo = _estilo(novo, loja)
    # esta resposta usa o contador atual; o estado salvo ja leva a proxima. Se a loja nao espelha o
    # jeito do cliente, o vocativo nem e usado: o contador fica parado
    notas = _notas(novo, novo.respostas_com_vocativo, estilo, loja, pergunta_o_nome=pergunta_o_nome)
    if estilo is not None:
        novo = replace(
            novo,
            tom_resposta=estilo.tom.value,
            fonte_estilo=estilo.fonte.value,
            emoji_resposta=estilo.emoji.value,
        )
    else:
        # sem estilo neste turno: as perguntas prontas voltam ao texto de sempre
        novo = replace(novo, fonte_estilo=None, emoji_resposta=None)
    if textos and novo.vocativo_cliente is not None and (estilo is None or estilo.espelha_vocativo):
        novo = replace(novo, respostas_com_vocativo=novo.respostas_com_vocativo + 1)
    return ResultadoEntrada(estado=novo, notas=notas)
