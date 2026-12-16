"""`FonteEstoqueErp` sobre o Mercado Phone: pagina `list_inventory` e mapeia por loja.

Uma leitura = marcas (uma vez) + todas as paginas do inventario da unidade. Se qualquer pagina
falhar, a excecao sobe e nada parcial e devolvido (o caso de uso mantem o estoque anterior).
`InventarioMercadoPhone.para_loja(filtro, regras)` traduz o inventario pelas regras de cadastro da
loja (spec 042): aparelhos viram linhas, duvidas viram pendentes, o resto e descarte; tambem conta
o que o ERP usa de tipo e disponibilidade (os "vistos") para a loja classificar.
O argumento que escolhe a unidade nas ferramentas do MCP e `system_unit_id` (o mesmo nome da
conexao; conferido no `tools/list` do servidor real); `list_brands` e pedido sem ele e, se o
servidor exigir a loja (`store_selection_required`), repetido com ele.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

from app.adapters.outbound.mercadophone.cliente import (
    ClienteMercadoPhone,
    MercadoPhoneUsoIndevido,
)
from app.adapters.outbound.mercadophone.mapear import (
    item_cadastro,
    item_da_loja,
    linha_de_estoque,
    mapa_de_marcas,
    mapear_forma_pagamento,
)
from app.application.config.modelos import LinhaEstoqueLocal
from app.application.estoque_erp import LeituraErp, LeituraUnidade
from app.domain.cadastro_erp import (
    AparelhoTraduzido,
    Descartado,
    ImportadoVisto,
    ItemCadastro,
    Pendente,
    RegrasCadastroErp,
    TextoVisto,
    VistosErp,
)
from app.domain.cadastro_erp_traducao import (
    assinatura,
    chave_modelo_do_item,
    descricao_sem_numeros,
    normalizar_texto,
    parece_celular,
    traduzir,
)
from app.domain.conexao_erp import ConexaoErp, UnidadeErp
from app.domain.oferta import MotivoDescarte
from app.domain.taxas_erp import FormaPagamentoErp

ARG_UNIDADE: Final = "system_unit_id"
_CHAVES_ID_DA_UNIDADE: Final = ("system_unit_id", "systemUnitId", "unit_id", "store_id", "id")
_LOJA_OBRIGATORIA: Final = "store_selection_required"
_EXEMPLOS_POR_TEXTO: Final = 3


class _Contagem:
    """Quantos itens usam um texto (tipo ou disponibilidade) e como ele veio do ERP."""

    __slots__ = ("exemplos", "parecem_celular", "quantidade", "texto")

    def __init__(self, texto: str) -> None:
        self.texto = texto
        self.quantidade = 0
        self.parecem_celular = 0
        self.exemplos: list[str] = []

    def somar(self, item: ItemCadastro) -> None:
        self.quantidade += 1
        if parece_celular(item):
            self.parecem_celular += 1
        exemplo = descricao_sem_numeros(item)
        if exemplo and exemplo not in self.exemplos and len(self.exemplos) < _EXEMPLOS_POR_TEXTO:
            self.exemplos.append(exemplo)

    def visto(self) -> TextoVisto:
        return TextoVisto(self.texto, self.quantidade, self.parecem_celular, tuple(self.exemplos))


def _contar(contagens: dict[str, _Contagem], texto: str | None, item: ItemCadastro) -> None:
    if texto is None:
        return
    chave = normalizar_texto(texto)
    if not chave:
        return
    contagens.setdefault(chave, _Contagem(texto)).somar(item)


def _ordenados(contagens: Mapping[str, _Contagem]) -> tuple[TextoVisto, ...]:
    ordem = sorted(contagens.items(), key=lambda par: (-par[1].quantidade, par[0]))
    return tuple(c.visto() for _, c in ordem)


@dataclass(frozen=True, slots=True)
class InventarioMercadoPhone:
    """Itens crus de uma unidade + marcas; traduz (puro, sem rede) para cada loja e suas regras."""

    itens: tuple[Mapping[str, Any], ...]
    marcas: Mapping[int, str]

    def para_loja(self, filtro_loja: str | None, regras: RegrasCadastroErp) -> LeituraErp:
        linhas: list[LinhaEstoqueLocal] = []
        pendentes: list[Pendente] = []
        descartes: Counter[MotivoDescarte] = Counter()
        importados: dict[int, ImportadoVisto] = {}
        tipos: dict[str, _Contagem] = {}
        disponibilidades: dict[str, _Contagem] = {}
        outra_loja = 0
        for bruto in self.itens:
            if isinstance(bruto, Mapping) and not item_da_loja(bruto, filtro_loja):
                outra_loja += 1
                continue
            item = item_cadastro(bruto, self.marcas)
            if item is None:
                descartes[MotivoDescarte.ITEM_MALFORMADO] += 1
                continue
            _contar(tipos, item.tipo, item)
            _contar(disponibilidades, item.disponibilidade, item)
            traducao = traduzir(item, regras)
            if isinstance(traducao, AparelhoTraduzido):
                linhas.append(linha_de_estoque(traducao))
                importados[item.erp_produto_id] = ImportadoVisto(
                    assinatura(item), chave_modelo_do_item(item)
                )
            elif isinstance(traducao, Pendente):
                pendentes.append(traducao)
            elif isinstance(traducao, Descartado):
                descartes[traducao.motivo] += 1
        return LeituraErp(
            linhas=tuple(linhas),
            lidos=len(self.itens),
            outra_loja=outra_loja,
            descartes=dict(descartes),
            pendentes=tuple(pendentes),
            vistos=VistosErp(
                _ordenados(tipos),
                _ordenados(disponibilidades),
                MappingProxyType(importados),
            ),
        )


class FonteEstoqueMercadoPhone:
    def __init__(self, cliente: ClienteMercadoPhone) -> None:
        self._cliente = cliente

    async def ler_unidade(self, system_unit_id: int) -> LeituraUnidade:
        marcas = await self._marcas(system_unit_id)
        itens = await self._cliente.paginar("list_inventory", {ARG_UNIDADE: system_unit_id})
        return InventarioMercadoPhone(tuple(itens), marcas)

    async def ler(self, conexao: ConexaoErp, regras: RegrasCadastroErp | None = None) -> LeituraErp:
        unidade = await self.ler_unidade(conexao.system_unit_id)
        return unidade.para_loja(conexao.filtro_loja, regras or RegrasCadastroErp.padrao())

    async def ler_formas_pagamento(self, system_unit_id: int) -> list[FormaPagamentoErp]:
        """Formas de pagamento da unidade com as taxas da maquininha (`list_payment_methods`).

        Le todas as paginas; item sem nome e descartado. Erro do cliente sobe como esta.
        """
        brutas = await self._cliente.paginar("list_payment_methods", {ARG_UNIDADE: system_unit_id})
        formas = (mapear_forma_pagamento(b) for b in brutas)
        return [f for f in formas if f is not None]

    async def unidade_existe(self, system_unit_id: int) -> bool:
        return any(_id_da_unidade(i) == system_unit_id for i in await self._lojas_da_chave())

    async def listar_unidades(self) -> list[UnidadeErp]:
        """As unidades da chave (`list_my_stores`), por nome; sem nome vira "Unidade <id>"."""
        unidades: list[UnidadeErp] = []
        for loja in await self._lojas_da_chave():
            unidade_id = _id_da_unidade(loja)
            if unidade_id is not None:
                unidades.append(UnidadeErp(unidade_id, _nome_da_unidade(loja, unidade_id)))
        return sorted(unidades, key=lambda u: (u.nome.casefold(), u.system_unit_id))

    async def _lojas_da_chave(self) -> list[Any]:
        resposta = await self._cliente.chamar("list_my_stores", {})
        # O servidor real devolve `stores`; `items` fica por tolerancia a resposta em lista.
        itens = resposta.get("stores", resposta.get("items"))
        return itens if isinstance(itens, list) else []

    async def _marcas(self, system_unit_id: int) -> dict[int, str]:
        try:
            brutas = await self._cliente.paginar("list_brands", {})
        except MercadoPhoneUsoIndevido as exc:
            if exc.codigo != _LOJA_OBRIGATORIA:
                raise
            brutas = await self._cliente.paginar("list_brands", {ARG_UNIDADE: system_unit_id})
        return mapa_de_marcas(brutas)


def _id_da_unidade(item: Any) -> int | None:
    if isinstance(item, int) and not isinstance(item, bool):
        return item
    if not isinstance(item, dict):
        return None
    for chave in _CHAVES_ID_DA_UNIDADE:
        valor = item.get(chave)
        if isinstance(valor, int) and not isinstance(valor, bool):
            return valor
        if isinstance(valor, str) and valor.strip().isdigit():
            return int(valor)
    return None


def _nome_da_unidade(item: Any, unidade_id: int) -> str:
    nome = item.get("name") or item.get("nome") if isinstance(item, dict) else None
    nome = " ".join(nome.split()) if isinstance(nome, str) else ""
    return nome or f"Unidade {unidade_id}"
