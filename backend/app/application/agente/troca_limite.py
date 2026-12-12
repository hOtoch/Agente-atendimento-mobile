"""Limite da troca: nunca passa do menor preco de venda do mesmo modelo e capacidade (spec 024)
nem do preco do aparelho desejado (spec 029).

A conta e do dominio (`limitar_troca`); aqui so se buscam os precos no estoque da loja. Sem o
modelo no estoque, ou com o estoque fora do ar, vale o valor da tabela (e o teto do desejado,
que o chamador ja conhece).
"""

from __future__ import annotations

from app.application.agente.contexto import ContextoFerramentas
from app.application.estoque import EstoqueIndisponivel
from app.domain.estoque import filtrar
from app.domain.troca import limitar_troca
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho


async def limitar_ao_preco_de_venda(
    ctx: ContextoFerramentas,
    modelo: ModeloAparelho,
    capacidade: Capacidade | None,
    valor: Dinheiro,
    preco_desejado: Dinheiro | None = None,
) -> tuple[Dinheiro, bool]:
    """O valor da troca limitado e se o limite foi aplicado (o valor da tabela era maior).

    `preco_desejado` e o preco do aparelho que o cliente compra (None = ainda nao se sabe qual).
    """
    try:
        itens = await ctx.estoque.buscar(ctx.loja_id, modelo)
    except EstoqueIndisponivel:
        itens = []
    precos = [i.preco_pix for i in filtrar(itens, modelo, capacidade)]
    limitado = limitar_troca(valor, precos, preco_desejado)
    return limitado, limitado < valor
