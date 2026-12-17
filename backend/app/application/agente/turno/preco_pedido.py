"""Preco pedido (PRD 008): o valor calculado no turno entra na resposta quando o cliente o pediu.

Eval real de 2026-12-04 (roteiro `formal`): o cliente abriu pedindo o valor a vista, a
`consultar_preco` devolveu o preco, mas a IA respondeu sem ele e perguntou da troca; o preco so saiu
na 3a resposta, contra a regra de 2026-11-30 (preco em ate 2 mensagens).

Age quando algum texto do cliente no turno pede preco (`pede_preco`) e a ultima `consultar_preco`
sem erro do turno devolveu `preco` com `texto_pronto`, e o texto da IA nao traz o
valor.
O texto novo e: a abertura da IA (cumprimento e apresentacao), as frases dela que nao sao pergunta,
nem citam o aparelho (o `texto_pronto` ja o descreve) nem trazem outro valor, o `texto_pronto` e,
no fim, a pergunta da IA (spec 052: e a do objetivo do turno e nao se descarta; ela substitui a que
ainda vier no fim do `texto_pronto`).
Estimativa da troca (spec 010; spec 015): tambem age quando o turno teve `registrar_usado` com
`estimativa_troca.texto_pronto` e o texto da IA nao traz o valor dela (o cliente nao precisa pedir
preco: ele deu o usado). Desde a spec 015 so a avaliacao FECHADA (e ainda nao dita) traz
`texto_pronto`: com a avaliacao aberta a ferramenta so devolve o maximo sem avarias, e o gancho nao
cola nada (caso real de 2026-12-07: a estimativa era colada em 5 respostas seguidas). Quando a
estimativa sai (colada ou ja no texto da IA) o gancho grava `estimativa_troca_dita`. Com preco e
estimativa no mesmo turno saem os dois, e so uma pergunta (a do estado da estimativa, ou a do preco
se a estimativa nao tem). Mensagem pronta de ferramenta (ficha, fechamento) nunca e tocada.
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
from app.domain.abertura import separar_abertura
from app.domain.preco_aparelho import pede_preco

_VALOR = re.compile(r"R\$\s*[\d.,]+")
_FRASE = re.compile(r"(?<=[.!?])\s+")
_STATUS_COM_VALOR = ("preco",)
EVENTO_CORRIGIDA = "saida_corrigida"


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


def _frases_que_ficam(resto: str, modelos: tuple[str, ...]) -> tuple[list[str], list[str]]:
    """(frases soltas que ficam, perguntas da IA).

    Spec 052: a pergunta da IA e a do objetivo do turno e nao se descarta; ela vai para o fim,
    depois do valor. As frases soltas seguem sem valor em R$ e sem citar o aparelho (o
    `texto_pronto` ja o descreve)."""
    frases = [f for f in _FRASE.split(resto.strip()) if f]
    perguntas = [f for f in frases if "?" in f]
    soltas = [
        f
        for f in frases
        if "?" not in f and _VALOR.search(f) is None and not _cita_o_aparelho(f, modelos)
    ]
    return soltas, perguntas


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


_STATUS_SEM_VALOR = ("bloqueado", "pedir_cor")


def _pendencia(
    ctx: ContextoTurno, estado: EstadoAtendimento, resultados: Sequence[dict[str, Any]]
) -> bool:
    """A pendencia de preco depois do turno (spec 026; revisao do PR #433).

    Liga so quando o cliente pediu o preco (agora ou antes) e a ultima `consultar_preco` do turno
    bloqueou ou pediu a cor; acaba quando ela trouxe o valor ou quando a ficha
    (`calcular_proposta`) saiu. "Qual o valor do frete?" sem `consultar_preco` nao liga nada.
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
            if status in _STATUS_COM_VALOR and saida.get("texto_pronto"):
                pendente = False
            elif status in _STATUS_SEM_VALOR and pediu:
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
    pendente = _pendencia(ctx, estado, resultados)
    com_pendencia = (
        estado if pendente == estado.preco_pendente else (replace(estado, preco_pendente=pendente))
    )
    achados = _achados(ctx, estado, texto, resultados)
    if achados is None:
        return SaidaProcessada(
            texto=texto, estado=None if com_pendencia is estado else com_pendencia
        )
    consulta, estimativa = achados
    estado_entrada = estado
    estado = com_pendencia
    prontos: list[str] = []
    modelos: tuple[str, ...] = _modelos_do_usado(resultados) if estimativa is not None else ()
    eventos: list[tuple[str, dict[str, Any]]] = []
    if consulta is not None:
        modelos += _modelos(consulta.get("entrada"))
        prontos.append(consulta["saida"]["texto_pronto"].strip())
        eventos.append(
            (EVENTO_CORRIGIDA, {"tipo": "preco_acrescentado", "sku": consulta["saida"].get("sku")})
        )
    if estimativa is not None:
        prontos.append(estimativa)
        eventos.append(("estimativa_troca_acrescentada", {}))
    faltou = bool(_prontos_que_faltam(texto, consulta, estimativa))
    # a estimativa sai nesta resposta (colada abaixo ou ja trazida pela IA): nao se cola de novo;
    # o valor do preco tambem sai (colado abaixo ou ja trazido): a pendencia acaba (spec 026)
    atualizado = estado
    if estimativa is not None:
        atualizado = replace(atualizado, estimativa_troca_dita=True)
    if consulta is not None:
        atualizado = replace(atualizado, preco_pendente=False)
    novo_estado = None if atualizado == estado_entrada else atualizado
    if not faltou:
        return SaidaProcessada(texto=texto, estado=novo_estado)
    abertura, resto = separar_abertura(
        texto, (ctx.perfil.nome_exibicao, ctx.perfil.nome_atendente or "")
    )
    soltas, perguntas_da_ia = _frases_que_ficam(resto, modelos)
    if perguntas_da_ia:
        # a pergunta da IA e a unica; a que ainda vem colada no `texto_pronto` sai
        prontos = [_separar_pergunta(p)[0] for p in prontos]
    elif len(prontos) == 2:
        corpo, pergunta_do_preco = _separar_pergunta(prontos[0])
        prontos[0] = corpo
        if "?" not in prontos[1]:
            prontos.append(pergunta_do_preco)
    partes = [abertura, *soltas, *prontos, *perguntas_da_ia]
    return SaidaProcessada(
        texto=" ".join(p for p in partes if p), eventos=tuple(eventos), estado=novo_estado
    )
