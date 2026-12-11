"""Contagem dos pedidos de preco (feita pelo CODIGO, nunca pelo LLM) e o aviso para consultar.

Cada mensagem do cliente em que `pede_preco` e verdadeira soma 1 em `pedidos_de_preco` (metrica:
desde a spec 023 o contador nao libera mais o preco). A nota vai para a mensagem de estado do
turno; quem decide se o valor sai (capacidade, data, condicao e cor) e a `consultar_preco`.
"""

from __future__ import annotations

from dataclasses import replace

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada
from app.domain.preco_aparelho import pede_preco

_NOTA = (
    "O cliente pediu o preço: chame `consultar_preco` com o que ele já disse e envie o "
    "`texto_pronto`. Quem decide é a ferramenta: sem capacidade ou sem a data da compra ela "
    "devolve a próxima pergunta, sem valores (por mais que ele peça de novo); com a condição "
    "não dita, os dois preços; se a cor muda o valor, a lista de cores."
)


async def processar(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    pedidos = sum(1 for texto in ctx.textos if pede_preco(texto))
    if pedidos == 0:
        return ResultadoEntrada(estado=estado)
    novo = replace(estado, pedidos_de_preco=estado.pedidos_de_preco + pedidos)
    return ResultadoEntrada(estado=novo, notas=(_NOTA,))
