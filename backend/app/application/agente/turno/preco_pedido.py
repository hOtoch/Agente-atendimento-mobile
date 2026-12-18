"""Preco pedido (PRD 008): o valor calculado no turno entra na resposta quando o cliente o pediu.

Eval real de 2026-12-04 (roteiro `formal`): o cliente abriu pedindo o valor a vista, a
`consultar_preco` devolveu o preco, mas a IA respondeu sem ele e perguntou da troca; o preco so saiu
na 3a resposta, contra a regra de 2026-11-30 (preco em ate 2 mensagens).

Spec 059 (EQ-461): o codigo NAO cola mais a frase do valor nem a da estimativa da troca (a voz da
IA vai inteira). `processar` so atualiza o estado (`preco_pendente`, `estimativa_troca_dita`) e
devolve o texto intacto; quem cobra o valor e o verificador `falta` (uma reescrita) e a falta que
sobra vira `conferencia_nao_cumprida` e a checagem `valor_liberado_nao_dito` da Qualidade da IA. A
pendencia do preco so acaba quando a resposta traz o valor (com `a_partir_de` ela fica: o valor
exato nao saiu).
O texto abaixo, sobre a colagem, e o historico das specs 054 a 026.

Age quando algum texto do cliente no turno pede preco (`pede_preco`) e a ultima `consultar_preco`
sem erro do turno devolveu `preco` com `texto_pronto`, e o texto da IA nao traz o
valor.

Spec 054: a colagem e a rede minima. O codigo so ACRESCENTA a frase do valor (o `texto_pronto` sem
a pergunta final) antes da ultima pergunta da IA (`inserir_antes_da_pergunta`); sem pergunta, no
fim, e ai o `texto_pronto` vai inteiro. Nenhuma frase da IA sai nem muda de lugar (antes o gancho
refazia o texto: tirava as frases que citavam o aparelho, reordenava e colava o `texto_pronto`).
Estimativa da troca (spec 010; spec 015): tambem age quando o turno teve `registrar_usado` com
`estimativa_troca.texto_pronto` e o texto da IA nao traz o valor dela (o cliente nao precisa pedir
preco: ele deu o usado). Desde a spec 015 so a avaliacao FECHADA (e ainda nao dita) traz
`texto_pronto`: com a avaliacao aberta a ferramenta so devolve o maximo sem avarias, e o gancho nao
cola nada (caso real de 2026-12-07: a estimativa era colada em 5 respostas seguidas). Quando a
estimativa sai (colada ou ja no texto da IA) o gancho grava `estimativa_troca_dita`. Com preco e
estimativa no mesmo turno entram as duas frases, na ordem preco e estimativa. Mensagem pronta de
ferramenta (ficha, fechamento) nunca e tocada.
O valor vem da ferramenta, nunca do modelo. Roda antes dos outros ganchos de saida.
Spec 017: a colagem e o ultimo recurso; antes dela o laco do turno roda o verificador `falta`
(mesmas condicoes) e pede a IA que reescreva uma vez. Ao colar grava `saida_corrigida`
(`preco_acrescentado`).
Spec 026 (caso real de 2026-12-11): "o cliente pediu" tambem vale quando `estado.preco_pendente`
(o pedido veio de um turno anterior e o valor ainda nao saiu: a `consultar_preco` bloqueou por
falta da data, por exemplo). Quando o valor sai (no texto da IA ou colado) a pendencia e apagada;
com `bloqueado`/`pedir_cor` ela continua. Pendencia de turno anterior e nenhuma `consultar_preco`
no turno: o verificador manda a IA chamar a ferramenta com o que o cliente ja disse.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.texto_resposta import e_mensagem_pronta
from app.application.agente.turno.tipos import ContextoTurno, SaidaProcessada
from app.domain.preco_aparelho import pede_preco

_VALOR = re.compile(r"R\$\s*[\d.,]+")
_STATUS_COM_VALOR = ("preco", "a_partir_de")
_STATUS_VALOR_EXATO = "preco"


def _normalizar(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto.lower())
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return re.sub(r"[\s*_]+", " ", sem_acento).strip()


def _ultimo_preco(resultados: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
    """O ultimo `consultar_preco` do turno, sem erro, `preco` com `texto_pronto`."""
    achado: dict[str, Any] | None = None
    for r in resultados:
        saida = r.get("saida")
        if r.get("nome") != "consultar_preco" or r.get("erro") or not isinstance(saida, dict):
            continue
        pronto = saida.get("texto_pronto")
        if saida.get("status") in _STATUS_COM_VALOR and isinstance(pronto, str) and pronto.strip():
            achado = r
    return achado


def _ja_traz_o_valor(texto: str, texto_pronto: str) -> bool:
    valor = _VALOR.search(texto_pronto)
    if valor is None:
        # sem valor para garantir (spec 028: a estimativa da troca sem o valor do usado, quando a
        # loja nao o mostra e a data da compra ainda nao saiu): nada a colar
        return True
    return _normalizar(valor.group()) in _normalizar(texto)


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


_STATUS_SEM_VALOR = ("bloqueado", "pedir_cor")


def _pendencia(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> bool:
    """A pendencia de preco depois do turno (spec 026; revisao do PR #433; spec 059).

    Liga quando o cliente pediu o preco (agora ou antes) e a ultima `consultar_preco` do turno
    bloqueou, pediu a cor, trouxe o `a_partir_de` ou trouxe o valor que a IA nao disse; acaba
    quando a resposta traz o valor exato (`preco`) ou quando a ficha (`calcular_proposta`) saiu.
    O `a_partir_de` mantem a pendencia: o valor exato ainda nao saiu. "Qual o valor do frete?" sem
    `consultar_preco` nao liga nada.
    """
    pendente = estado.preco_pendente
    pediu = pendente or any(pede_preco(t) for t in ctx.textos)
    for r in resultados:
        saida = r.get("saida")
        if r.get("erro") or not isinstance(saida, dict):
            continue
        if r.get("nome") == "calcular_proposta":
            pendente = False
        elif r.get("nome") == "consultar_preco":
            status = saida.get("status")
            pronto = saida.get("texto_pronto")
            if status == _STATUS_VALOR_EXATO and isinstance(pronto, str) and pronto.strip():
                dito = (
                    not texto.strip()
                    or e_mensagem_pronta(texto, resultados)
                    or _ja_traz_o_valor(texto, pronto)
                )
                pendente = pediu and not dito
            elif (status == "a_partir_de" or status in _STATUS_SEM_VALOR) and pediu:
                pendente = True
    return pendente


def pendencia_no_descarte(
    ctx: ContextoTurno,
    antes: EstadoAtendimento,
    depois: EstadoAtendimento,
    resultados: Sequence[dict[str, Any]],
) -> bool:
    """A pendencia quando a resposta e descartada (o cliente nao viu nada; revisao do PR #433).

    Continua a de antes, a que a ferramenta ligou neste turno e tambem o pedido deste turno cuja
    `consultar_preco` ja tinha o valor: ele foi calculado, mas nao chegou ao cliente.
    """
    pediu = antes.preco_pendente or any(pede_preco(t) for t in ctx.textos)
    consultou = any(r.get("nome") == "consultar_preco" and not r.get("erro") for r in resultados)
    return antes.preco_pendente or depois.preco_pendente or (pediu and consultou)


def _achados(
    ctx: ContextoTurno, estado: EstadoAtendimento, texto: str, resultados: Sequence[dict[str, Any]]
) -> tuple[dict[str, Any] | None, str | None] | None:
    """(consulta de preco, estimativa da troca) que o turno pede; None se o gancho nao age."""
    if not texto.strip():
        return None
    pediu = estado.preco_pendente or any(pede_preco(t) for t in ctx.textos)
    consulta = _ultimo_preco(resultados) if pediu else None
    estimativa = _ultima_estimativa(resultados)
    if (consulta is None and estimativa is None) or e_mensagem_pronta(texto, resultados):
        return None
    return consulta, estimativa


def _prontos_que_faltam(
    texto: str, consulta: dict[str, Any] | None, estimativa: str | None
) -> list[str]:
    """Os `texto_pronto` (preco, estimativa) cujo valor o texto da IA nao traz."""
    faltam: list[str] = []
    if consulta is not None:
        pronto = consulta["saida"]["texto_pronto"].strip()
        if not _ja_traz_o_valor(texto, pronto):
            faltam.append(pronto)
    if estimativa is not None and not _ja_traz_o_valor(texto, estimativa):
        faltam.append(estimativa)
    return faltam


def _nota_de_chamar_a_ferramenta(
    ctx: ContextoTurno, estado: EstadoAtendimento, texto: str, resultados: Sequence[dict[str, Any]]
) -> str | None:
    """Pendencia de um turno anterior e a IA nem chamou `consultar_preco`: pede a chamada.

    So a pendencia herdada (o turno nao traz um pedido novo, que ja recebe a nota de entrada) e so
    sem nenhuma `consultar_preco` no turno: com `bloqueado`/`pedir_cor` a IA seguiu a ferramenta.
    """
    if (
        not estado.preco_pendente
        or not texto.strip()
        or any(pede_preco(t) for t in ctx.textos)
        or e_mensagem_pronta(texto, resultados)
        or any(r.get("nome") == "consultar_preco" for r in resultados)
    ):
        return None
    return (
        "o cliente pediu o preço antes e ainda não recebeu o valor. Chame `consultar_preco` com o "
        "que ele já disse (modelo, capacidade e condição) e envie o `texto_pronto` que a "
        "ferramenta devolver, com as suas palavras e sem mudar nenhum número"
    )


async def falta(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> str | None:
    """Verificador (spec 017): a nota do valor que a IA esqueceu, com o texto da ferramenta.

    As mesmas condicoes do `processar`; a IA reescreve com as palavras dela antes de o gancho
    colar o texto pronto. O valor vem da ferramenta, nunca do modelo.
    """
    achados = _achados(ctx, estado, texto, resultados)
    if achados is None:
        return _nota_de_chamar_a_ferramenta(ctx, estado, texto, resultados)
    faltam = _prontos_que_faltam(texto, *achados)
    if not faltam:
        return None
    valores = " ".join(f'"{p}"' for p in faltam)
    return (
        "o cliente precisa ver o valor calculado pelo sistema e a sua resposta não o traz. "
        f"Diga-o com as suas palavras, sem mudar nenhum número: {valores}"
    )


async def processar(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    """So atualiza o estado; o texto da IA sai intacto (spec 059: nada de frase colada)."""
    atualizado = estado
    pendente = _pendencia(ctx, estado, texto, resultados)
    if pendente != estado.preco_pendente:
        atualizado = replace(atualizado, preco_pendente=pendente)
    # a estimativa fechada entra no estado como dita (a IA nao a repete a cada turno), mesmo que o
    # texto nao a traga: ela nao e mais colada
    achados = _achados(ctx, estado, texto, resultados)
    if achados is not None and achados[1] is not None:
        atualizado = replace(atualizado, estimativa_troca_dita=True)
    return SaidaProcessada(texto=texto, estado=None if atualizado == estado else atualizado)
