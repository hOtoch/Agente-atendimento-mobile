"""Perguntas paralelas do cliente e FAQ da loja (#107).

`antes` roda antes do LLM: extrai as perguntas do que o cliente escreveu no turno (por regras, em
`domain/intencoes.py`), grava em `estado.perguntas_abertas` (a lista vale para a rodada: cada turno
a reescreve) e entrega ao modelo uma nota com o que responder TAMBEM, na mesma mensagem: a
resposta pronta do FAQ (com os dados da loja) ou a ferramenta a chamar (brinde e desconto).

`depois` roda sobre o texto final: pergunta de FAQ que o modelo nao cobriu ganha a linha do FAQ,
dita pelo codigo, antes da pergunta final da mensagem (a IA continua fazendo uma pergunta so).
Pergunta que tem ferramenta (brinde, desconto, preco, troca) nao ganha linha: quem decide e a
ferramenta. Campo da loja vazio: nada e acrescentado e a nota manda dizer que o vendedor confirma.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada, SaidaProcessada
from app.domain.intencoes import (
    FAQ,
    Pergunta,
    TipoPergunta,
    extrair_perguntas,
    responder_faq,
    resposta_cobre,
)

_ROTULO = {
    TipoPergunta.HORARIO_DIA: "horário",
    TipoPergunta.ENDERECO: "endereço",
    TipoPergunta.GARANTIA: "garantia",
    TipoPergunta.ENTREGA: "entrega",
}
_INSTRUCAO_FERRAMENTA = {
    TipoPergunta.BRINDE: (
        "brinde → chame `liberar_desconto('brinde_ou_beneficio')` e avise que um vendedor vai ver"
    ),
    TipoPergunta.DESCONTO: "desconto → chame `liberar_desconto('mais_desconto')`",
    TipoPergunta.PRECO: (
        "preço → só com a ficha completa (`calcular_proposta`); senão diga o que falta"
    ),
    TipoPergunta.TROCA: "troca → registre o aparelho com `registrar_usado` e siga a qualificação",
}
_SEM_DADO = "diga que o vendedor confirma esse dado, sem inventar"


def _para_dict(p: Pergunta) -> dict[str, Any]:
    return {"tipo": p.tipo.value, "dia": p.dia, "trecho": p.trecho}


def _de_dict(d: dict[str, Any]) -> Pergunta | None:
    try:
        return Pergunta(TipoPergunta(d["tipo"]), d.get("dia"), d.get("trecho") or "")
    except (KeyError, ValueError):
        return None


def _item_da_nota(p: Pergunta, ctx: ContextoTurno) -> str | None:
    if p.tipo in FAQ:
        rotulo = p.dia if p.dia is not None else _ROTULO[p.tipo]
        resposta = responder_faq(p, ctx.perfil, hoje=ctx.hoje)
        return f"{rotulo} → {resposta if resposta is not None else _SEM_DADO}"
    return _INSTRUCAO_FERRAMENTA.get(p.tipo)


async def antes(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    achadas = extrair_perguntas("\n".join(ctx.textos))
    abertas = tuple(_para_dict(p) for p in achadas)
    if abertas != estado.perguntas_abertas:
        estado = replace(estado, perguntas_abertas=abertas)
    itens = [item for p in achadas if (item := _item_da_nota(p, ctx)) is not None]
    if not itens:
        return ResultadoEntrada(estado=estado)
    nota = (
        "O cliente também perguntou: responda TAMBÉM, na mesma mensagem, e siga com uma "
        "pergunta só sua. " + "; ".join(itens) + "."
    )
    return ResultadoEntrada(estado=estado, notas=(nota,))


_RE_FIM_DE_FRASE = re.compile(r"[.!?]\s+|\n+")


def _antes_da_pergunta_final(texto: str, linha: str) -> str:
    """Poe `linha` antes da ultima frase se ela for pergunta (a pergunta segue por ultimo)."""
    corpo = texto.rstrip()
    if not corpo.endswith("?"):
        return f"{corpo} {linha}"
    corte = None
    for corte in _RE_FIM_DE_FRASE.finditer(corpo[:-1]):  # noqa: B007 - queremos a ultima
        pass
    if corte is None:
        return f"{linha} {corpo}"
    fim_da_cabeca = corte.start() + (0 if "\n" in corte.group() else 1)
    sep = "\n" if "\n" in corte.group() else " "
    return f"{corpo[:fim_da_cabeca]}{sep}{linha}{sep}{corpo[corte.end() :]}"


async def depois(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    linhas: list[str] = []
    tipos: list[str] = []
    for d in estado.perguntas_abertas:
        p = _de_dict(d)
        if p is None or p.tipo not in FAQ:
            continue
        resposta = responder_faq(p, ctx.perfil, hoje=ctx.hoje)
        if resposta is None or resposta in linhas:
            continue
        if resposta_cobre(p, ctx.perfil, texto, hoje=ctx.hoje):
            continue
        linhas.append(resposta)
        if p.tipo.value not in tipos:
            tipos.append(p.tipo.value)
    if not linhas:
        return SaidaProcessada(texto=texto)
    return SaidaProcessada(
        texto=_antes_da_pergunta_final(texto, " ".join(linhas)),
        eventos=(("faq_acrescentada", {"tipos": tipos}),),
    )
