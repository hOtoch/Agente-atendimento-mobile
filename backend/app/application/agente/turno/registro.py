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
from app.domain.registro import (
    PerfilCliente,
    Registro,
    detectar_registro,
    instrucao_perfil,
    linha_de_registro,
    usa_emoji,
    vocativo,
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


def _notas(estado: EstadoAtendimento) -> tuple[str, ...]:
    registro = _como_registro(estado.registro_cliente)
    if registro is None:
        return ()
    notas = [
        linha_de_registro(
            registro,
            tratamento=estado.tratamento,
            usa_emoji=estado.cliente_usa_emoji,
            vocativo=estado.vocativo_cliente,
        )
    ]
    if estado.nome_cliente:
        notas.append(f"Nome do cliente: {estado.nome_cliente}.")
    perfil = instrucao_perfil(_como_perfil(estado.perfil_cliente))
    if perfil:
        notas.append(perfil)
    return tuple(notas)


async def processar(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    textos = [t for t in (_sem_prefixo(t) for t in ctx.textos) if t]
    registro = _como_registro(estado.registro_cliente)
    for t in textos:
        registro = detectar_registro(t, registro)
    novo = estado
    if textos:
        novo = replace(
            estado,
            registro_cliente=None if registro is None else registro.value,
            mensagens_cliente=estado.mensagens_cliente + len(textos),
            cliente_usa_emoji=estado.cliente_usa_emoji or any(usa_emoji(t) for t in textos),
            vocativo_cliente=next(
                (v for t in reversed(textos) if (v := vocativo(t))), estado.vocativo_cliente
            ),
        )
    return ResultadoEntrada(estado=novo, notas=_notas(novo))
