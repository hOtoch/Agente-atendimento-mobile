"""Limite da troca: nunca passa do menor preco de venda do mesmo modelo e capacidade (spec 024).

A conta e do dominio (`limitar_troca`); aqui so se buscam os precos no estoque da loja. Sem o
modelo no estoque, ou com o estoque fora do ar, vale o valor da tabela.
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
) -> tuple[Dinheiro, bool]:
    """O valor da troca limitado e se o limite foi aplicado (o valor da tabela era maior)."""
    try:
        itens = await ctx.estoque.buscar(ctx.loja_id, modelo)
    except EstoqueIndisponivel:
        return valor, False
    limitado = limitar_troca(valor, (i.preco_pix for i in filtrar(itens, modelo, capacidade)))
    return limitado, limitado < valor
