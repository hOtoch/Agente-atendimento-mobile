"""Gancho `repeticao` (spec 010): a mesma pergunta nunca sai em duas respostas seguidas.

Caso real de 2026-12-05 (PRD 010): "Qual capacidade voce prefere?" 6 vezes seguidas, "Qual cor?" 7
vezes: o cliente nao respondeu e a IA perguntou de novo. O codigo decide e garante:

- `antes` (entrada): compara as perguntas da ultima resposta enviada (`estado.perguntas_anteriores`)
  com o que o cliente escreveu neste turno (`domain/repeticao.ignoradas`). Para cada assunto
  ignorado a nota do turno proibe repetir e traz o padrao do assunto. Com a capacidade ignorada
  grava `capacidade_ignorada` (libera a faixa "a partir de"); a marca cai quando a capacidade
  entra na ficha.
- `depois` (saida, antes da `validacao_saida`): se o modelo insistiu, tira do texto a frase-pergunta
  desse assunto. So remove, nunca escreve. Se o texto ficasse vazio, mantem o original e registra
  o evento `pergunta_repetida`.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada, SaidaProcessada
from app.domain.repeticao import AssuntoPergunta, assuntos_da_resposta, ignoradas, padrao

_ROTULO: dict[AssuntoPergunta, str] = {
    AssuntoPergunta.CAPACIDADE: "da capacidade",
    AssuntoPergunta.COR: "da cor",
    AssuntoPergunta.ORCAMENTO: "do orçamento",
    AssuntoPergunta.DATA: "da data",
    AssuntoPergunta.PAGAMENTO: "da forma de pagamento",
    AssuntoPergunta.PARCELAS: "das parcelas",
    AssuntoPergunta.TROCA: "da troca",
    AssuntoPergunta.ESTADO_USADO: "do estado do usado",
    AssuntoPergunta.RETIRADA: "da retirada",
}


def _anteriores(estado: EstadoAtendimento) -> tuple[AssuntoPergunta, ...]:
    """Os assuntos gravados; valor desconhecido (estado antigo) e ignorado."""
    achados: list[AssuntoPergunta] = []
    for valor in estado.perguntas_anteriores:
        try:
            achados.append(AssuntoPergunta(valor))
        except ValueError:
            continue
    return tuple(achados)


def _ignorados(ctx: ContextoTurno, estado: EstadoAtendimento) -> tuple[AssuntoPergunta, ...]:
    return ignoradas(_anteriores(estado), ctx.textos)


async def antes(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    ignorados = _ignorados(ctx, estado)
    if estado.ficha.interesse.capacidade is not None:
        marca = False
    else:
        marca = estado.capacidade_ignorada or AssuntoPergunta.CAPACIDADE in ignorados
    if marca != estado.capacidade_ignorada:
        estado = replace(estado, capacidade_ignorada=marca)
    notas = tuple(
        f"O cliente não respondeu à sua pergunta {_ROTULO[a]}. Regra do turno: {padrao(a)}."
        for a in ignorados
    )
    return ResultadoEntrada(estado=estado, notas=notas)


# separador = espaco depois de ponto final/interrogacao/exclamacao, ou quebra de linha
_SEPARADOR = re.compile(r"((?<=[.!?])[ \t]+|\n+)")
_PARAGRAFOS = re.compile(r"\n{3,}")
_ESPACO_ANTES_DA_QUEBRA = re.compile(r"[ \t]+\n")


def _tirar(texto: str, ignorados: tuple[AssuntoPergunta, ...]) -> str:
    """O texto sem as frases-pergunta dos assuntos ignorados (a quebra de linha da frase fica)."""
    partes = _SEPARADOR.split(texto)  # frase, separador, frase, separador, ..., frase
    saida: list[str] = []
    for i in range(0, len(partes), 2):
        frase = partes[i]
        sep = partes[i + 1] if i + 1 < len(partes) else ""
        if frase.rstrip().endswith("?") and set(assuntos_da_resposta(frase)) & set(ignorados):
            frase = ""
            sep = sep if "\n" in sep else ""
        saida.extend((frase, sep))
    limpo = _ESPACO_ANTES_DA_QUEBRA.sub("\n", "".join(saida))
    return _PARAGRAFOS.sub("\n\n", limpo).strip()


async def depois(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    ignorados = _ignorados(ctx, estado)
    if not ignorados:
        return SaidaProcessada(texto=texto)
    achados = set(assuntos_da_resposta(texto)) & set(ignorados)
    if not achados:
        return SaidaProcessada(texto=texto)
    novo = _tirar(texto, ignorados)
    if not novo:
        evento = ("pergunta_repetida", {"assuntos": [a.value for a in ignorados if a in achados]})
        return SaidaProcessada(texto=texto, eventos=(evento,))
    return SaidaProcessada(texto=novo)
