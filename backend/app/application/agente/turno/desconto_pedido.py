"""Gancho `desconto_pedido` (spec 028, T3): pedido de desconto, concorrente e contraproposta.

Caso de 2026-12-11 (iPhone 15 Pro Max seminovo com um iPhone 12 na troca, preco com a troca
R$ 3.470,00 no Pix, ja mostrado): "Consegue melhorar esse valor?" foi respondido sem chamar
`liberar_desconto` (a IA repetiu o preco e ofereceu uma cor MAIS CARA); "vi mais barato em outra
loja", sem valor, foi ignorado; "se fizer 3.300 no Pix eu fecho hoje" saiu sem comparacao. A
regra e do codigo (CLAUDE.md 1.1), em duas camadas, a partir da fala (`domain/negociacao_fala`):

- valor + concorrente ("na outra loja esta R$ 3.200") ou contraproposta ("faz 3.300?"), com preco
  mostrado: `comparar_concorrente(valor)`;
- pedido de desconto ("consegue melhorar esse valor?", "tem desconto?"), com preco mostrado:
  `liberar_desconto`;
- cita o concorrente sem valor ("vi mais barato em outra loja"), com ou sem preco mostrado:
  pedir quanto estava (candidato `VALOR_CONCORRENTE`), sem chamar nada.

1. `antes`: a nota ao LLM com a ferramenta (ou o fato do concorrente sem valor, com o candidato
   `VALOR_CONCORRENTE`: spec 052, quem pergunta e o objetivo do turno);
2. `falta` (verificador, spec 017): se a rodada terminou sem a ferramenta (ou, sem valor, sem pedir
   o valor), a IA reescreve. Mensagem pronta de ferramenta (ficha, fechamento) nunca e tocada.

O texto do degrau, da comparacao e da cor mais barata vem sempre da ferramenta; o gancho so garante
que ela foi chamada. A ameaca de ir embora tem o gancho dela (`ameaca`).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from decimal import Decimal
from enum import StrEnum
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.texto_resposta import e_mensagem_pronta
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada
from app.domain.negociacao_fala import (
    ameaca_ir_embora,
    cita_concorrente,
    faz_contraproposta,
    pede_desconto,
    valor_citado,
)
from app.domain.proximo_passo import Candidato, Passo

_FERRAMENTAS_QUE_RESOLVEM = frozenset(
    {"liberar_desconto", "comparar_concorrente", "chamar_vendedor"}
)
_PERGUNTA_DO_VALOR = re.compile(r"\b(?:quanto|valor|preco|qual|estava|cobrav\w*)\b")


class _Fala(StrEnum):
    DESCONTO = "desconto"
    COMPARAR = "comparar"
    CONCORRENTE_SEM_VALOR = "concorrente_sem_valor"


def _nota_de_desconto() -> str:
    return (
        "O cliente pediu desconto e o preço do aparelho já foi mostrado: chame `liberar_desconto` "
        "(pedido `mais_desconto`) agora e responda com o `texto_pronto` que ela devolver (ou, se "
        "passar ao vendedor, avise o cliente). Não repita o preço, não ofereça outra cor que "
        "não seja mais barata e não compare valores de bases diferentes (com e sem a troca)."
    )


def _nota_de_comparar(valor: Decimal) -> str:
    return (
        f"O cliente citou o valor {valor} (concorrente ou contraproposta) e o preço do aparelho "
        f"já foi mostrado: chame `comparar_concorrente` com valor {valor} agora e responda com o "
        "`texto_pronto` que ela devolver (ou, se passar ao vendedor, avise o cliente). Não "
        "invente desconto nem confirme o valor do cliente de cabeça."
    )


_NOTA_SEM_VALOR = (
    "O cliente citou um concorrente sem dizer o valor: sem o valor não há o que comparar, então "
    "não chame `comparar_concorrente`. Não cite desconto antes de chamar a ferramenta."
)


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", sem_acento).strip()


def _pergunta_o_valor(texto: str) -> bool:
    """Alguma frase que termina em '?' fala do valor ('Quanto estava?', 'Qual era o valor?')."""
    frases = re.split(r"(?<=[.!?])\s+", _normalizar(texto))
    return any(f.endswith("?") and _PERGUNTA_DO_VALOR.search(f) for f in frases)


def _classificar(texto: str) -> tuple[_Fala, Decimal | None] | None:
    if ameaca_ir_embora(texto):
        return None  # a ameaca tem o gancho dela (`ameaca`): uma nota so
    valor = valor_citado(texto)
    if valor is not None and (cita_concorrente(texto) or faz_contraproposta(texto)):
        return _Fala.COMPARAR, valor
    if pede_desconto(texto):
        return _Fala.DESCONTO, None
    if cita_concorrente(texto):
        return _Fala.CONCORRENTE_SEM_VALOR, None
    return None


def _situacao(ctx: ContextoTurno, estado: EstadoAtendimento) -> tuple[_Fala, Decimal | None] | None:
    """O que o cliente falou neste turno (a ultima mensagem que pede algo) e o que isso exige."""
    if estado.handoff_solicitado:
        return None
    for texto in reversed(ctx.textos):
        achada = _classificar(texto)
        if achada is None:
            continue
        if achada[0] is not _Fala.CONCORRENTE_SEM_VALOR and estado.preco_mostrado is None:
            return None  # sem preco mostrado a ferramenta nao tem o que comparar
        return achada
    return None


def _resolvida(resultados: Sequence[dict[str, Any]]) -> bool:
    return any(r.get("nome") in _FERRAMENTAS_QUE_RESOLVEM and not r.get("erro") for r in resultados)


def _chamou(resultados: Sequence[dict[str, Any]], nome: str) -> bool:
    return any(r.get("nome") == nome for r in resultados)


async def antes(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    situacao = _situacao(ctx, estado)
    if situacao is None:
        return ResultadoEntrada(estado=estado)
    fala, valor = situacao
    if fala is _Fala.COMPARAR and valor is not None:
        nota = _nota_de_comparar(valor)
    elif fala is _Fala.DESCONTO:
        nota = _nota_de_desconto()
    else:
        nota = _NOTA_SEM_VALOR
    candidatos = (
        (Candidato(Passo.VALOR_CONCORRENTE, origem="desconto_pedido"),)
        if fala is _Fala.CONCORRENTE_SEM_VALOR
        else ()
    )
    return ResultadoEntrada(estado=estado, notas=(nota,), candidatos=candidatos)


async def falta(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> str | None:
    """Verificador: a IA respondeu sem a ferramenta (ou, sem valor, sem perguntar o valor)."""
    if not texto.strip() or e_mensagem_pronta(texto, resultados):
        return None
    situacao = _situacao(ctx, estado)
    if situacao is None:
        return None
    fala, valor = situacao
    if fala is _Fala.CONCORRENTE_SEM_VALOR:
        if _pergunta_o_valor(texto) and not _chamou(resultados, "comparar_concorrente"):
            return None
        return (
            "o cliente disse que viu mais barato em outro lugar sem dizer o valor. A resposta "
            "precisa pedir quanto estava, e `comparar_concorrente` não se chama sem o valor"
        )
    if _resolvida(resultados):
        return None
    if fala is _Fala.COMPARAR and valor is not None:
        return (
            f"o cliente citou o valor {valor} (concorrente ou contraproposta). Chame "
            f"`comparar_concorrente` com valor {valor} e responda com o `texto_pronto` dela"
        )
    return (
        "o cliente pediu desconto e o preço já foi mostrado. Chame `liberar_desconto` (pedido "
        "`mais_desconto`) e responda com o `texto_pronto` dela, sem repetir o preço nem oferecer "
        "outra cor que seja mais cara"
    )
