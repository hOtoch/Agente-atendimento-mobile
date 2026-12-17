"""Gancho `repeticao` (spec 010; spec 015): nem a mesma pergunta nem a mesma frase saem em duas
respostas seguidas.

Caso real de 2026-12-05 (PRD 010): "Qual capacidade voce prefere?" 6 vezes seguidas, "Qual cor?" 7
vezes: o cliente nao respondeu e a IA perguntou de novo. O codigo decide e garante:

- `antes` (entrada): compara as perguntas da ultima resposta enviada (`estado.perguntas_anteriores`)
  com o que o cliente escreveu neste turno (`domain/repeticao.ignoradas`). Para cada assunto
  ignorado a nota do turno e um fato ("o cliente nao respondeu; a loja assumiu Y", spec 052: o
  assunto ignorado entra em `pular` pela situacao do turno e o decisor escolhe o passo, sem ordem
  de pergunta nem de tamanho aqui). Com a capacidade ignorada
  grava `capacidade_ignorada` (so registro: desde a spec 023 a faixa "a partir de" acabou e o
  preco continua travado na capacidade); a marca cai quando a capacidade entra na ficha.
- `depois` (saida, antes da `validacao_saida`): se o modelo insistiu, tira do texto a frase-pergunta
  desse assunto. So remove, nunca escreve; ao remover grava `saida_corrigida` com o tipo
  `pergunta_repetida`. Se o texto ficasse vazio, mantem o original e registra o evento
  `pergunta_repetida` (aviso, sem correcao).
- `depois`, frase repetida (spec 015): tira da resposta as frases com valor em R$ ou o aviso de
  pre-analise que ja estavam na ultima resposta da IA (`estado.ultima_resposta_ia`; criterio em
  `domain/repeticao.frases_repetidas`). Caso real de 2026-12-07: 5 respostas seguidas repetiram
  "Pela tabela, seu iPhone 11 256GB vale ate R$ 1.050,00 [...] Com a troca [...] R$ 3.950,00". Nao
  corta quando o cliente pediu preco ou o valor da troca nesta mensagem, quando a resposta e uma
  mensagem pronta de ferramenta (o resumo do pedido repete o aviso de proposito) nem a estimativa
  final da troca, que sai uma vez por construcao. Ao retirar grava `saida_corrigida` com o tipo
  `frase_repetida` (e o evento `frase_repetida` com a contagem). Sempre grava a resposta enviada
  em `ultima_resposta_ia`.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.texto_resposta import e_mensagem_pronta
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada, SaidaProcessada
from app.domain.intencoes import TipoPergunta, extrair_perguntas
from app.domain.preco_aparelho import pede_preco
from app.domain.repeticao import (
    CAMPO_DO_ASSUNTO,
    AssuntoPergunta,
    assuntos_da_resposta,
    frases_repetidas,
    ignoradas,
    podem_ser_perguntados_de_novo,
    sem_frases,
)

EVENTO = "saida_corrigida"

_ROTULO: dict[AssuntoPergunta, str] = {
    AssuntoPergunta.CAPACIDADE: "da capacidade",
    AssuntoPergunta.CONDICAO: "de novo ou seminovo",
    AssuntoPergunta.COR: "da cor",
    AssuntoPergunta.ORCAMENTO: "do orçamento",
    AssuntoPergunta.DATA: "da data",
    AssuntoPergunta.PAGAMENTO: "da forma de pagamento",
    AssuntoPergunta.PARCELAS: "das parcelas",
    AssuntoPergunta.TROCA: "da troca",
    AssuntoPergunta.ESTADO_USADO: "do estado do usado",
    AssuntoPergunta.RETIRADA: "da retirada",
}

_ASSUMIDO: dict[AssuntoPergunta, str] = {
    AssuntoPergunta.CAPACIDADE: (
        "a loja assumiu a capacidade mais cara (o sistema já marcou: consultar_preco usa a maior)"
    ),
    AssuntoPergunta.CONDICAO: (
        "a loja assumiu a condição de maior valor (o sistema já marcou: consultar_preco usa a "
        "mais cara)"
    ),
    AssuntoPergunta.COR: (
        "a loja assumiu a cor mais cara (o sistema já marcou); se consultar_preco devolver "
        "pedir_cor (a cor muda o valor), o texto_pronto dela é o que vale"
    ),
    AssuntoPergunta.ORCAMENTO: (
        "a loja segue sem o orçamento: recomendar_aparelho funciona sem ele, com iPhones de "
        "entrada e o preço"
    ),
    AssuntoPergunta.DATA: (
        "sem a data o valor do aparelho não sai; 'ainda não sei' vale como resposta"
    ),
    AssuntoPergunta.PAGAMENTO: (
        "a loja segue sem a forma de pagamento: vale o valor no Pix e o máximo de parcelas no "
        "cartão"
    ),
    AssuntoPergunta.PARCELAS: "a loja assumiu o máximo de parcelas no cartão",
    AssuntoPergunta.TROCA: "a loja segue sem saber da troca: o preço sai sem ela",
    AssuntoPergunta.ESTADO_USADO: (
        "o estado do usado segue em aberto: vale o valor 'até' da troca"
    ),
    AssuntoPergunta.RETIRADA: "a retirada segue em aberto",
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


def _marcar_sem_preferencia(
    estado: EstadoAtendimento, ignorados: tuple[AssuntoPergunta, ...]
) -> EstadoAtendimento:
    """Spec 037: capacidade, condicao ou cor ignoradas nao travam: entram em
    `ficha.interesse.sem_preferencia` e `consultar_preco` usa a opcao mais cara (o codigo decide,
    nao o prompt). So marca o que ainda falta na ficha; a data continua travando."""
    interesse = estado.ficha.interesse
    ja_na_ficha = {
        AssuntoPergunta.CAPACIDADE: interesse.capacidade,
        AssuntoPergunta.CONDICAO: interesse.condicao,
        AssuntoPergunta.COR: interesse.cor,
    }
    novos = {
        CAMPO_DO_ASSUNTO[a] for a in ignorados if a in CAMPO_DO_ASSUNTO and ja_na_ficha[a] is None
    }
    if not novos or novos <= interesse.sem_preferencia:
        return estado
    ficha = estado.ficha.com_interesse(sem_preferencia=interesse.sem_preferencia | novos)
    return replace(estado, ficha=ficha)


async def antes(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    ignorados = _ignorados(ctx, estado)
    if estado.ficha.interesse.capacidade is not None:
        marca = False
    else:
        marca = estado.capacidade_ignorada or AssuntoPergunta.CAPACIDADE in ignorados
    if marca != estado.capacidade_ignorada:
        estado = replace(estado, capacidade_ignorada=marca)
    estado = _marcar_sem_preferencia(estado, ignorados)
    notas = tuple(
        f"O cliente não respondeu à pergunta {_ROTULO[a]}; {_ASSUMIDO[a]}." for a in ignorados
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


def _cliente_pediu_valor(ctx: ContextoTurno) -> bool:
    """O cliente pediu preco ou o valor do usado nesta mensagem: o valor pode se repetir."""
    if any(pede_preco(t) for t in ctx.textos):
        return True
    tipos = {p.tipo for p in extrair_perguntas("\n".join(ctx.textos))}
    return bool(tipos & {TipoPergunta.PRECO, TipoPergunta.VALOR_TROCA})


def _estimativa_do_turno(resultados: Sequence[dict[str, Any]]) -> bool:
    """O turno teve a estimativa final da troca (`registrar_usado` com `texto_pronto`)."""
    for r in resultados:
        saida = r.get("saida")
        if r.get("nome") != "registrar_usado" or r.get("erro") or not isinstance(saida, dict):
            continue
        estimativa = saida.get("estimativa_troca")
        if isinstance(estimativa, dict) and estimativa.get("texto_pronto"):
            return True
    return False


_FERRAMENTAS_DE_PRECO = frozenset({"consultar_preco", "calcular_proposta", "liberar_desconto"})


def _consultou_preco(resultados: Sequence[dict[str, Any]]) -> bool:
    """O turno consultou preco com sucesso: a resposta e a conta que o cliente pediu."""
    return any(r.get("nome") in _FERRAMENTAS_DE_PRECO and not r.get("erro") for r in resultados)


def _sem_frase_repetida(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> tuple[str, int]:
    """(texto sem as frases repetidas, quantas saíram)."""
    if (
        _cliente_pediu_valor(ctx)
        or e_mensagem_pronta(texto, resultados)
        or _estimativa_do_turno(resultados)
        or _consultou_preco(resultados)
    ):
        return texto, 0
    repetidas = frases_repetidas(texto, estado.ultima_resposta_ia)
    if not repetidas:
        return texto, 0
    novo = sem_frases(texto, repetidas)
    return (novo, len(repetidas)) if novo != texto else (texto, 0)


def _pediu_a_cor(resultados: Sequence[dict[str, Any]]) -> bool:
    """`consultar_preco` devolveu `pedir_cor` neste turno."""
    return any(
        r.get("nome") == "consultar_preco"
        and isinstance(r.get("saida"), dict)
        and r["saida"].get("status") == "pedir_cor"
        for r in resultados
    )


async def depois(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    eventos: list[tuple[str, dict[str, Any]]] = []
    ignorados = _ignorados(ctx, estado)
    de_novo = podem_ser_perguntados_de_novo(ignorados, ctx.textos)
    ignorados = tuple(a for a in ignorados if a not in de_novo)
    if _pediu_a_cor(resultados):
        # spec 023: a cor muda o valor e a insistencia e do codigo (`pedir_cor`), nao do modelo
        ignorados = tuple(a for a in ignorados if a is not AssuntoPergunta.COR)
    achados = set(assuntos_da_resposta(texto)) & set(ignorados) if ignorados else set()
    if achados:
        novo = _tirar(texto, ignorados)
        if novo:
            texto = novo
            eventos.append((EVENTO, {"tipo": "pergunta_repetida"}))
        else:
            eventos.append(
                ("pergunta_repetida", {"assuntos": [a.value for a in ignorados if a in achados]})
            )
    texto, retiradas = _sem_frase_repetida(ctx, estado, texto, resultados)
    if retiradas:
        eventos.append(("frase_repetida", {"frases": retiradas}))
        eventos.append((EVENTO, {"tipo": "frase_repetida"}))
    return SaidaProcessada(
        texto=texto,
        eventos=tuple(eventos),
        estado=replace(estado, ultima_resposta_ia=texto),
    )
