"""`ConferenciaItemErp` sobre o Mercado Phone: confere UM SKU ao vivo (1 chamada, sem marcas).

`list_inventory(sku=..., system_unit_id=..., limit=...)` faz busca PARCIAL por SKU e, por padrao,
so devolve itens com quantidade > 0: o resultado e filtrado pelo SKU EXATO e nenhum item exato
significa vendido. A marca (`marcaId -> nome`) vem da linha local, entao nao ha `list_brands` por
conferencia. Sem conexao ativa ou sem chave da loja, nada e conferido (nem chama a rede).

O item e traduzido com as regras de cadastro da loja (spec 042). So some do estoque o que o ERP
diz estar indisponivel ou sem quantidade; um item que virou pendente (ou caiu por outro motivo,
como sem preco) fica "nao conferido" e o dado local continua valendo: pendente nunca vira vendido.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from typing import Any, Final
from uuid import UUID

from app.adapters.outbound.mercadophone.cliente import (
    LIMITE_MAXIMO_PAGINA,
    ErroMercadoPhone,
    ProvedorCliente,
)
from app.adapters.outbound.mercadophone.fonte import ARG_UNIDADE
from app.adapters.outbound.mercadophone.mapear import (
    item_cadastro,
    item_da_loja,
    linha_de_estoque,
)
from app.application.config.portas import RepositorioConexaoErp
from app.application.estoque_ao_vivo import ConferenciaAoVivo
from app.domain.cadastro_erp import AparelhoTraduzido, Descartado, RegrasCadastroErp
from app.domain.cadastro_erp_traducao import traduzir
from app.domain.estoque import ItemEstoque
from app.domain.oferta import MotivoDescarte

_PREFIXO_SKU_SINTETICO: Final = "MP-"
"""`item_cadastro` inventa `MP-<id>` sem SKU no ERP: nao da para filtrar por ele."""
_SOMEM_DO_ESTOQUE: Final = frozenset({MotivoDescarte.INDISPONIVEL, MotivoDescarte.SEM_QUANTIDADE})

RegrasDaLoja = Callable[[UUID], Awaitable[RegrasCadastroErp]]
"""As regras de cadastro da loja (lidas do banco, numa sessao curta, a cada conferencia)."""


class ConferenciaItemMercadoPhone:
    def __init__(
        self,
        conexoes: RepositorioConexaoErp,
        provedor: ProvedorCliente,
        regras: RegrasDaLoja,
    ) -> None:
        self._conexoes = conexoes
        self._provedor = provedor
        self._regras = regras

    async def conferir(self, loja_id: UUID, item: ItemEstoque) -> ConferenciaAoVivo:
        conexao = await self._conexoes.obter(loja_id)
        if conexao is None or not conexao.ativo:
            return ConferenciaAoVivo.nao_conferido()
        cliente = await self._provedor(loja_id)
        if cliente is None:
            return ConferenciaAoVivo.nao_conferido()

        resposta = await cliente.chamar(
            "list_inventory",
            {ARG_UNIDADE: conexao.system_unit_id, "sku": item.sku, "limit": LIMITE_MAXIMO_PAGINA},
        )
        itens = resposta.get("items")
        if not isinstance(itens, list):
            raise ErroMercadoPhone("list_inventory: resposta sem 'items'")
        exato = next((i for i in itens if _sku_do_item(i) == item.sku), None)
        if exato is None:
            if item.sku.startswith(_PREFIXO_SKU_SINTETICO):
                return ConferenciaAoVivo.nao_conferido()
            return ConferenciaAoVivo.indisponivel()

        if not item_da_loja(exato, conexao.filtro_loja):
            return ConferenciaAoVivo.indisponivel()  # passou para outra loja
        cadastro = item_cadastro(exato, _marcas_da_linha_local(exato, item))
        if cadastro is None:
            return ConferenciaAoVivo.nao_conferido()
        traducao = traduzir(cadastro, await self._regras(loja_id))
        if isinstance(traducao, AparelhoTraduzido):
            return ConferenciaAoVivo.disponivel(linha_de_estoque(traducao))
        if isinstance(traducao, Descartado) and traducao.motivo in _SOMEM_DO_ESTOQUE:
            return ConferenciaAoVivo.indisponivel()
        return ConferenciaAoVivo.nao_conferido()  # pendente ou outro descarte: o local fica


def _sku_do_item(bruto: Any) -> str | None:
    if not isinstance(bruto, Mapping):
        return None
    sku = bruto.get("sku")
    return " ".join(sku.split()) if isinstance(sku, str) else None


def _marcas_da_linha_local(bruto: Mapping[str, Any], item: ItemEstoque) -> dict[int, str]:
    marca_id = bruto.get("marcaId")
    if isinstance(marca_id, int) and not isinstance(marca_id, bool):
        return {marca_id: item.modelo.marca}
    return {}
