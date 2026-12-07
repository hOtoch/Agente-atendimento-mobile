"""Preco pedido (PRD 008): o valor calculado no turno entra na resposta quando o cliente o pediu.

Eval real de 2026-12-04 (roteiro `formal`): o cliente abriu pedindo o valor a vista, a
`consultar_preco` devolveu o preco, mas a IA respondeu sem ele e perguntou da troca; o preco so saiu
na 3a resposta, contra a regra de 2026-11-30 (preco em ate 2 mensagens).

Age quando algum texto do cliente no turno pede preco (`pede_preco`) e a ultima `consultar_preco`
sem erro do turno devolveu `preco` ou `faixa` com `texto_pronto`, e o texto da IA nao traz o valor.
O texto novo e: a abertura da IA (cumprimento e apresentacao), as frases dela que nao sao pergunta,
nem citam o aparelho (o `texto_pronto` ja o descreve) nem trazem outro valor, e o `texto_pronto`.
Estimativa da troca (spec 010; spec 015): tambem age quando o turno teve `registrar_usado` com
`estimativa_troca.texto_pronto` e o texto da IA nao traz o valor dela (o cliente nao precisa pedir
preco: ele deu o usado). Desde a spec 015 so a avaliacao FECHADA (e ainda nao dita) traz
`texto_pronto`: com a avaliacao aberta a ferramenta so devolve o maximo sem avarias, e o gancho nao
cola nada (caso real de 2026-12-07: a estimativa era colada em 5 respostas seguidas). Quando a
estimativa sai (colada ou ja no texto da IA) o gancho grava `estimativa_troca_dita`. Com preco e
estimativa no mesmo turno saem os dois, e so uma pergunta (a do estado da estimativa, ou a do preco
se a estimativa nao tem). Mensagem pronta de ferramenta (ficha, fechamento) nunca e tocada.
O valor vem da ferramenta, nunca do modelo. Roda antes de todos os outros
ganchos de saida: as respostas de FAQ e o elogio entram depois, sobre o texto ja com o preco.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.aprovacao import _e_mensagem_pronta
from app.application.agente.turno.tipos import ContextoTurno, SaidaProcessada
from app.domain.abertura import separar_abertura
from app.domain.preco_aparelho import pede_preco

_VALOR = re.compile(r"R\$\s*[\d.,]+")
_FRASE = re.compile(r"(?<=[.!?])\s+")
_STATUS_COM_VALOR = ("preco", "faixa")


def _normalizar(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto.lower())
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return re.sub(r"[\s*_]+", " ", sem_acento).strip()


def _ultimo_preco(resultados: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
    """O ultimo `consultar_preco` do turno, sem erro, com `status` preco/faixa e `texto_pronto`."""
    achado: dict[str, Any] | None = None
    for r in resultados:
        saida = r.get("saida")
        if r.get("nome") != "consultar_preco" or r.get("erro") or not isinstance(saida, dict):
            continue
        pronto = saida.get("texto_pronto")
        if saida.get("status") in _STATUS_COM_VALOR and isinstance(pronto, str) and pronto.strip():
            achado = r
    return achado


def _modelos(entrada: Any) -> tuple[str, ...]:
    """O modelo consultado ("iphone 15 pro max") e sem a marca ("15 pro max")."""
    modelo = entrada.get("modelo") if isinstance(entrada, dict) else None
    if not isinstance(modelo, str) or not modelo.strip():
        return ()
    completo = _normalizar(modelo)
    _, _, sem_marca = completo.partition(" ")
    return (completo, sem_marca) if sem_marca else (completo,)


def _cita_o_aparelho(frase: str, modelos: tuple[str, ...]) -> bool:
    limpa = _normalizar(frase)
    return "iphone" in limpa or any(m in limpa for m in modelos)


def _frases_que_ficam(resto: str, modelos: tuple[str, ...]) -> list[str]:
    return [
        frase
        for frase in _FRASE.split(resto.strip())
        if frase
        and "?" not in frase
        and _VALOR.search(frase) is None
        and not _cita_o_aparelho(frase, modelos)
    ]


def _ja_traz_o_valor(texto: str, texto_pronto: str) -> bool:
    valor = _VALOR.search(texto_pronto)
    return valor is not None and _normalizar(valor.group()) in _normalizar(texto)


def _ultima_estimativa(resultados: Sequence[dict[str, Any]]) -> str | None:
    """O `texto_pronto` da ultima estimativa da troca do turno (`registrar_usado` sem erro)."""
    achado: str | None = None
    for r in resultados:
        saida = r.get("saida")
        if r.get("nome") != "registrar_usado" or r.get("erro") or not isinstance(saida, dict):
            continue
        estimativa = saida.get("estimativa_troca")
        pronto = estimativa.get("texto_pronto") if isinstance(estimativa, dict) else None
        if isinstance(pronto, str) and pronto.strip():
            achado = pronto.strip()
    return achado


def _modelos_do_usado(resultados: Sequence[dict[str, Any]]) -> tuple[str, ...]:
    modelos: list[str] = []
    for r in resultados:
        if r.get("nome") == "registrar_usado":
            modelos.extend(_modelos(r.get("entrada")))
    return tuple(modelos)


def _separar_pergunta(pronto: str) -> tuple[str, str]:
    """(texto sem a pergunta final, pergunta final); a pergunta e "" se o texto nao termina em ?."""
    frases = _FRASE.split(pronto)
    if len(frases) > 1 and frases[-1].endswith("?"):
        return " ".join(frases[:-1]), frases[-1]
    return pronto, ""


async def processar(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    if not texto.strip():
        return SaidaProcessada(texto=texto)
    consulta = _ultimo_preco(resultados) if any(pede_preco(t) for t in ctx.textos) else None
    estimativa = _ultima_estimativa(resultados)
    if (consulta is None and estimativa is None) or _e_mensagem_pronta(texto, resultados):
        return SaidaProcessada(texto=texto)
    prontos: list[str] = []
    modelos: tuple[str, ...] = _modelos_do_usado(resultados) if estimativa is not None else ()
    eventos: list[tuple[str, dict[str, Any]]] = []
    faltou = False
    if consulta is not None:
        pronto = consulta["saida"]["texto_pronto"].strip()
        faltou = not _ja_traz_o_valor(texto, pronto)
        modelos += _modelos(consulta.get("entrada"))
        prontos.append(pronto)
        eventos.append(("preco_acrescentado", {"sku": consulta["saida"].get("sku")}))
    if estimativa is not None:
        faltou = faltou or not _ja_traz_o_valor(texto, estimativa)
        prontos.append(estimativa)
        eventos.append(("estimativa_troca_acrescentada", {}))
    # a estimativa sai nesta resposta (colada abaixo ou ja trazida pela IA): nao se cola de novo
    novo_estado = None if estimativa is None else replace(estado, estimativa_troca_dita=True)
    if not faltou:
        return SaidaProcessada(texto=texto, estado=novo_estado)
    if len(prontos) == 2:
        corpo, pergunta_do_preco = _separar_pergunta(prontos[0])
        prontos[0] = corpo
        if "?" not in prontos[1]:
            prontos.append(pergunta_do_preco)
    abertura, resto = separar_abertura(
        texto, (ctx.perfil.nome_exibicao, ctx.perfil.nome_atendente or "")
    )
    partes = [abertura, *_frases_que_ficam(resto, modelos), *prontos]
    return SaidaProcessada(
        texto=" ".join(p for p in partes if p), eventos=tuple(eventos), estado=novo_estado
    )
