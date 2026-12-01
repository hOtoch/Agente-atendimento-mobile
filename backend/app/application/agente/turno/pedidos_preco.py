"""Contagem dos pedidos de preco (feita pelo CODIGO, nunca pelo LLM) e o aviso de preco liberado.

Cada mensagem do cliente em que `pede_preco` e verdadeira soma 1 em `pedidos_de_preco`. A nota vai
para a mensagem de estado do turno; quem decide se o valor sai e a ferramenta `consultar_preco`.
"""

from __future__ import annotations

from dataclasses import replace

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada
from app.domain.preco_aparelho import liberar_preco_aparelho, pede_preco

_NOTA_LIBERADO_POR_PEDIDOS = (
    "O cliente já pediu preço {n} vezes: o preço do aparelho está liberado, chame "
    "`consultar_preco` agora (sem dados completos ela devolve uma faixa 'a partir de')."
)
_NOTA_LIBERADO_POR_PRODUTO = (
    "O cliente pediu o preço e o aparelho já está definido: chame `consultar_preco` agora."
)
_NOTA_AINDA_NAO_LIBERADO = (
    "O cliente pediu o preço, mas o aparelho ainda não está definido: chame `consultar_preco` "
    "com o que ele já disse; ela devolve a próxima pergunta, sem valores."
)


async def processar(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    pedidos = sum(1 for texto in ctx.textos if pede_preco(texto))
    if pedidos == 0:
        return ResultadoEntrada(estado=estado)
    novo = replace(estado, pedidos_de_preco=estado.pedidos_de_preco + pedidos)
    definido = novo.ficha.interesse.sku_estoque_confirmado is not None
    if novo.pedidos_de_preco >= 2:
        nota = _NOTA_LIBERADO_POR_PEDIDOS.format(n=novo.pedidos_de_preco)
    elif liberar_preco_aparelho(definido, novo.pedidos_de_preco):
        nota = _NOTA_LIBERADO_POR_PRODUTO
    else:
        nota = _NOTA_AINDA_NAO_LIBERADO
    return ResultadoEntrada(estado=novo, notas=(nota,))
