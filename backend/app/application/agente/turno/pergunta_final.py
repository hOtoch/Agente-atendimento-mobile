"""Gancho `pergunta_final` (spec 016): toda resposta puxa o proximo item que falta na ficha.

Caso real de 2026-12-07 (PRD 016): no meio da avaliacao do usado o cliente pediu o preco do
iPhone 16; a IA respondeu so o preco e parou, e a pergunta da carcaca so veio depois. O prompt ja
manda terminar com uma pergunta, mas o codigo e quem garante (regra 1): se o texto nao tem
nenhuma pergunta de verdade e ainda ha pendencia, acrescenta no fim a frase pronta da proxima
pendencia (`domain/pergunta_pendente`) e grava o evento `pergunta_acrescentada`. O estado nao muda.

Nada e acrescentado com o texto vazio, com o vendedor chamado (`handoff_solicitado` ou
`chamar_vendedor` na rodada), com o acordo fechado (`estado.acordo` ou `fechar_acordo` na
rodada), com o cliente se despedindo (`e_despedida`), com ele ameacando ir embora
(`ameaca_ir_embora`, spec 024: a resposta e a contraproposta, nunca pergunta de cadastro) nem sem
pendencia a perguntar. A pendencia
cujo assunto o cliente ignorou neste turno (`domain/repeticao.ignoradas`) e pulada: pergunta a
seguinte. Roda antes da `validacao_saida`.
Spec 017: a frase pronta e o ultimo recurso; antes dela o laco do turno roda o verificador `falta`
(mesmas condicoes) e pede a IA que reescreva a resposta terminando com a pergunta, uma vez.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, SaidaProcessada
from app.domain.ficha import Pendencia
from app.domain.negociacao_fala import ameaca_ir_embora
from app.domain.pergunta_pendente import e_despedida, pergunta_da_pendencia, proxima_pendencia
from app.domain.repeticao import AssuntoPergunta, ignoradas, podem_ser_perguntados_de_novo

EVENTO = "pergunta_acrescentada"

_PERGUNTA_DE_VERDADE = re.compile(r"\?(?=\s|$)")  # o "?" de uma URL (a?id=3) nao e pergunta
_FERRAMENTAS_QUE_ENCERRAM = frozenset({"chamar_vendedor", "fechar_acordo"})

_ASSUNTO_DA_PENDENCIA: dict[Pendencia, AssuntoPergunta] = {
    Pendencia.APARELHO_CAPACIDADE: AssuntoPergunta.CAPACIDADE,
    Pendencia.ESTOQUE_CONFIRMADO: AssuntoPergunta.COR,
    Pendencia.TEM_TROCA: AssuntoPergunta.TROCA,
    Pendencia.USADO_TELA: AssuntoPergunta.ESTADO_USADO,
    Pendencia.USADO_TRASEIRA: AssuntoPergunta.ESTADO_USADO,
    Pendencia.USADO_CARCACA: AssuntoPergunta.ESTADO_USADO,
    Pendencia.USADO_BATERIA: AssuntoPergunta.ESTADO_USADO,
    Pendencia.DATA_COMPRA: AssuntoPergunta.DATA,
    Pendencia.PAGAMENTO_TIPO: AssuntoPergunta.PAGAMENTO,
    Pendencia.PAGAMENTO_PARCELAS: AssuntoPergunta.PARCELAS,
}


def tem_pergunta(texto: str) -> bool:
    return _PERGUNTA_DE_VERDADE.search(texto) is not None


def _assuntos_ignorados(
    ctx: ContextoTurno, estado: EstadoAtendimento
) -> frozenset[AssuntoPergunta]:
    anteriores: list[AssuntoPergunta] = []
    for valor in estado.perguntas_anteriores:
        try:
            anteriores.append(AssuntoPergunta(valor))
        except ValueError:
            continue  # estado antigo com assunto que nao existe mais
    ignorados = ignoradas(anteriores, ctx.textos)
    # spec 023: capacidade e data travam o preco; quem pede o preco ouve de novo o que falta
    de_novo = podem_ser_perguntados_de_novo(ignorados, ctx.textos)
    return frozenset(a for a in ignorados if a not in de_novo)


def _encerrou_a_rodada(resultados: Sequence[dict[str, Any]]) -> bool:
    return any(r.get("nome") in _FERRAMENTAS_QUE_ENCERRAM and not r.get("erro") for r in resultados)


def _proxima(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> tuple[Pendencia, str] | None:
    """(pendencia, frase pronta) que faltou perguntar neste texto; None se o gancho nao age."""
    if (
        not texto.strip()
        or tem_pergunta(texto)
        or estado.handoff_solicitado
        or estado.acordo is not None
        or _encerrou_a_rodada(resultados)
        or e_despedida(ctx.textos)
        or any(ameaca_ir_embora(t) for t in ctx.textos)  # spec 024: ameaca nunca leva cadastro
    ):
        return None
    ignorados = _assuntos_ignorados(ctx, estado)
    pular = {p for p, a in _ASSUNTO_DA_PENDENCIA.items() if a in ignorados}
    pendencia = proxima_pendencia(estado.ficha, pular=pular)
    if pendencia is None:
        return None
    frase = pergunta_da_pendencia(pendencia, formas_aceitas=ctx.formas_aceitas, ficha=estado.ficha)
    return None if frase is None else (pendencia, frase)


async def falta(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> str | None:
    """Verificador (spec 017): a nota da pergunta que a IA esqueceu (as mesmas condicoes do
    `processar`); a IA reescreve a resposta terminando com ela, antes de a frase ser colada."""
    achada = _proxima(ctx, estado, texto, resultados)
    if achada is None:
        return None
    return (
        "a resposta não termina com uma pergunta e ainda falta algo no atendimento. Termine com "
        f'uma única pergunta, com as suas palavras, sobre isto: "{achada[1]}"'
    )


async def processar(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    achada = _proxima(ctx, estado, texto, resultados)
    if achada is None:
        return SaidaProcessada(texto=texto)
    pendencia, frase = achada
    corpo = texto.rstrip()
    separador = "\n\n" if "\n" in corpo else " "
    return SaidaProcessada(
        texto=f"{corpo}{separador}{frase}",
        eventos=((EVENTO, {"pendencia": pendencia.name}),),
    )
