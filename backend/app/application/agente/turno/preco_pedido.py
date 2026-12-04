"""Preco pedido (PRD 008): o valor calculado no turno entra na resposta quando o cliente o pediu.

Eval real de 2026-12-04 (roteiro `formal`): o cliente abriu pedindo o valor a vista, a
`consultar_preco` devolveu o preco, mas a IA respondeu sem ele e perguntou da troca; o preco so saiu
na 3a resposta, contra a regra de 2026-11-30 (preco em ate 2 mensagens).

Age quando algum texto do cliente no turno pede preco (`pede_preco`) e a ultima `consultar_preco`
sem erro do turno devolveu `preco` ou `faixa` com `texto_pronto`, e o texto da IA nao traz o valor.
O texto novo e: a abertura da IA (cumprimento e apresentacao), as frases dela que nao sao pergunta,
nem citam o aparelho (o `texto_pronto` ja o descreve) nem trazem outro valor, e o `texto_pronto`.
Mensagem pronta de ferramenta (ficha, fechamento) nunca e tocada. O valor vem da ferramenta, nunca
do modelo. Roda antes de todos os outros ganchos de saida: as respostas de FAQ e o elogio entram
depois, sobre o texto ja com o preco.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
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


async def processar(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    if not texto.strip() or not any(pede_preco(t) for t in ctx.textos):
        return SaidaProcessada(texto=texto)
    consulta = _ultimo_preco(resultados)
    if consulta is None or _e_mensagem_pronta(texto, resultados):
        return SaidaProcessada(texto=texto)
    saida = consulta["saida"]
    pronto = saida["texto_pronto"].strip()
    if _ja_traz_o_valor(texto, pronto):
        return SaidaProcessada(texto=texto)
    abertura, resto = separar_abertura(
        texto, (ctx.perfil.nome_exibicao, ctx.perfil.nome_atendente or "")
    )
    partes = [abertura, *_frases_que_ficam(resto, _modelos(consulta.get("entrada"))), pronto]
    sku = saida.get("sku")
    return SaidaProcessada(
        texto=" ".join(p for p in partes if p),
        eventos=(("preco_acrescentado", {"sku": sku}),),
    )
