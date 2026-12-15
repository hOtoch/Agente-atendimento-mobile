"""`ConferenciaItemMercadoPhone`: 1 chamada `list_inventory(sku=...)` e mapeamento do item exato.

Servidor MCP falso em memoria (`tests/mercadophone_falso.py`), dados SINTETICOS.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import replace
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import pytest

from app.adapters.outbound.mercadophone.cliente import ClienteMercadoPhone, MercadoPhoneIndisponivel
from app.adapters.outbound.mercadophone.conferencia import ConferenciaItemMercadoPhone
from app.application.config.memoria import MemoriaConexaoErp
from app.application.estoque import EstoqueIndisponivel
from app.application.estoque_ao_vivo import ConferenciaItemErp, SituacaoAoVivo
from app.application.relogio import RelogioFalso
from app.domain.cadastro_erp import RegrasCadastroErp
from app.domain.conexao_erp import ConexaoErp
from app.domain.estoque import Condicao, ItemEstoque
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho
from tests.mercadophone_falso import CHAVE, URL, McpFalso, item

LOJA = uuid4()
PADRAO = RegrasCadastroErp.padrao()


def _com(regras: RegrasCadastroErp) -> Callable[[UUID], Awaitable[RegrasCadastroErp]]:
    async def carregar(loja_id: UUID) -> RegrasCadastroErp:
        return regras

    return carregar


def local(sku: str, marca: str = "Apple", modelo: str = "iPhone 15 Pro") -> ItemEstoque:
    return ItemEstoque(
        sku=sku,
        modelo=ModeloAparelho.de(modelo, marca),
        capacidade=Capacidade("256gb"),
        cor="Preto",
        condicao=Condicao.SEMINOVO,
        preco_pix=Dinheiro.de(Decimal("4200")),
        quantidade=1,
    )


async def montar(
    mcp: McpFalso,
    *,
    conexao: ConexaoErp | None | str = "ativa",
    cliente: bool = True,
    regras: RegrasCadastroErp = PADRAO,
) -> ConferenciaItemMercadoPhone:
    conexoes = MemoriaConexaoErp()
    if conexao == "ativa":
        conexao = ConexaoErp(loja_id=LOJA, system_unit_id=4, filtro_loja="Loja A", ativo=True)
    if isinstance(conexao, ConexaoErp):
        await conexoes.salvar(conexao)
    http = ClienteMercadoPhone(mcp.cliente_http(), URL, CHAVE, relogio=RelogioFalso())

    async def provedor(loja_id: UUID) -> ClienteMercadoPhone | None:
        return http if cliente else None

    return ConferenciaItemMercadoPhone(conexoes, provedor, _com(regras))


async def _sem_cliente(loja_id: UUID) -> ClienteMercadoPhone | None:
    return None


def test_implementa_a_porta() -> None:
    conferencia: ConferenciaItemErp = ConferenciaItemMercadoPhone(
        MemoriaConexaoErp(), _sem_cliente, _com(PADRAO)
    )
    assert conferencia is not None


async def test_usa_cliente_da_loja() -> None:
    """Duas conversas de lojas diferentes: o provedor e chamado com o `loja_id` de cada uma."""
    outra_loja = uuid4()
    conexoes = MemoriaConexaoErp()
    await conexoes.salvar(ConexaoErp(loja_id=LOJA, system_unit_id=4, ativo=True))
    await conexoes.salvar(ConexaoErp(loja_id=outra_loja, system_unit_id=5, ativo=True))
    mcp_a = McpFalso({4: [item(7, sku="TESTE-A", preco=4300)]})
    mcp_b = McpFalso({5: [item(8, sku="TESTE-A", preco=3900)]})
    por_loja = {
        LOJA: ClienteMercadoPhone(mcp_a.cliente_http(), URL, "chave-a", relogio=RelogioFalso()),
        outra_loja: ClienteMercadoPhone(
            mcp_b.cliente_http(), URL, "chave-b", relogio=RelogioFalso()
        ),
    }
    pedidos: list[UUID] = []

    async def provedor(loja_id: UUID) -> ClienteMercadoPhone | None:
        pedidos.append(loja_id)
        return por_loja[loja_id]

    conferencia = ConferenciaItemMercadoPhone(conexoes, provedor, _com(PADRAO))

    a = await conferencia.conferir(LOJA, local("TESTE-A"))
    b = await conferencia.conferir(outra_loja, local("TESTE-A"))

    assert pedidos == [LOJA, outra_loja]
    assert a.linha is not None and a.linha.erp_produto_id == 7
    assert b.linha is not None and b.linha.erp_produto_id == 8
    assert mcp_a.chamadas_de("list_inventory")[0]["system_unit_id"] == 4
    assert mcp_b.chamadas_de("list_inventory")[0]["system_unit_id"] == 5


async def test_sem_chave_nao_conferido() -> None:
    mcp = McpFalso({4: [item(7, sku="TESTE-A")]})

    r = await (await montar(mcp, cliente=False)).conferir(LOJA, local("TESTE-A"))

    assert r.situacao is SituacaoAoVivo.NAO_CONFERIDO
    assert mcp.chamadas == []  # sem rede


async def test_item_disponivel_devolve_a_linha_do_erp_com_o_id_do_produto() -> None:
    mcp = McpFalso({4: [item(7, sku="TESTE-A", preco=4300)]})

    r = await (await montar(mcp)).conferir(LOJA, local("TESTE-A"))

    assert r.situacao is SituacaoAoVivo.DISPONIVEL
    assert r.linha is not None
    assert (r.linha.sku, r.linha.preco_pix.valor, r.linha.erp_produto_id) == (
        "TESTE-A",
        Decimal("4300.00"),
        7,
    )


async def test_uma_unica_chamada_filtrada_por_sku_e_unidade_sem_list_brands() -> None:
    mcp = McpFalso({4: [item(7, sku="TESTE-A")]})

    await (await montar(mcp)).conferir(LOJA, local("TESTE-A"))

    assert len(mcp.chamadas) == 1
    nome, args = mcp.chamadas[0]
    assert nome == "list_inventory"
    assert args["sku"] == "TESTE-A" and args["system_unit_id"] == 4


async def test_busca_parcial_do_erp_so_vale_pelo_sku_exato() -> None:
    mcp = McpFalso({4: [item(1, sku="TESTE-A10", preco=1), item(2, sku="TESTE-A", preco=4300)]})

    r = await (await montar(mcp)).conferir(LOJA, local("TESTE-A"))

    assert r.linha is not None and r.linha.erp_produto_id == 2


async def test_so_com_parciais_o_item_foi_vendido() -> None:
    mcp = McpFalso({4: [item(1, sku="TESTE-A10")]})

    r = await (await montar(mcp)).conferir(LOJA, local("TESTE-A"))

    assert r.situacao is SituacaoAoVivo.INDISPONIVEL and r.linha is None


async def test_sku_ausente_no_erp_e_vendido() -> None:
    r = await (await montar(McpFalso({4: []}))).conferir(LOJA, local("TESTE-A"))
    assert r.situacao is SituacaoAoVivo.INDISPONIVEL


async def test_quantidade_zero_no_erp_e_indisponivel() -> None:
    mcp = McpFalso({4: [item(7, sku="TESTE-A", quantidade=0)]})
    # o ERP real nem devolve quantidade 0 por padrao; o fake devolve se o filtro nao a esconder
    r = await (await montar(mcp)).conferir(LOJA, local("TESTE-A"))
    assert r.situacao is SituacaoAoVivo.INDISPONIVEL


async def test_item_que_a_loja_marcou_como_indisponivel_no_erp_some_do_estoque() -> None:
    mcp = McpFalso({4: [item(7, sku="TESTE-A", disponibilidade="Vendido")]})
    regras = replace(PADRAO, indisponiveis=frozenset({"vendido"}))
    r = await (await montar(mcp, regras=regras)).conferir(LOJA, local("TESTE-A"))
    assert r.situacao is SituacaoAoVivo.INDISPONIVEL


async def test_disponibilidade_que_a_loja_ainda_nao_classificou_nao_vira_vendido() -> None:
    """Pendente nunca vira "vendido": o dado local fica."""
    mcp = McpFalso({4: [item(7, sku="TESTE-A", disponibilidade="Vendido")]})
    r = await (await montar(mcp)).conferir(LOJA, local("TESTE-A"))
    assert r.situacao is SituacaoAoVivo.NAO_CONFERIDO and r.linha is None


async def test_item_que_virou_pendente_nao_remove_o_sku() -> None:
    """Ex.: o ERP mudou o estado para um texto que a loja nunca ensinou."""
    mcp = McpFalso({4: [item(7, sku="TESTE-A", estado="NAO SEI")]})
    r = await (await montar(mcp)).conferir(LOJA, local("TESTE-A"))
    assert r.situacao is SituacaoAoVivo.NAO_CONFERIDO and r.linha is None


async def test_as_regras_da_loja_valem_na_conferencia() -> None:
    mcp = McpFalso(
        {4: [item(7, sku="TESTE-A", tipo="IOS", disponibilidade="DISPONIVEL.", preco=4300)]}
    )
    sem = await (await montar(mcp)).conferir(LOJA, local("TESTE-A"))
    assert sem.situacao is SituacaoAoVivo.NAO_CONFERIDO

    regras = replace(
        PADRAO,
        tipos_celular=frozenset({"ios"}),
        disponiveis=frozenset({"disponivel."}),
    )
    com = await (await montar(mcp, regras=regras)).conferir(LOJA, local("TESTE-A"))
    assert com.situacao is SituacaoAoVivo.DISPONIVEL
    assert com.linha is not None and com.linha.preco_pix.valor == Decimal("4300.00")


async def test_regras_sao_pedidas_com_a_loja_da_conferencia() -> None:
    outra_loja = uuid4()
    conexoes = MemoriaConexaoErp()
    await conexoes.salvar(ConexaoErp(loja_id=outra_loja, system_unit_id=4, ativo=True))
    mcp = McpFalso({4: [item(7, sku="TESTE-A")]})
    http = ClienteMercadoPhone(mcp.cliente_http(), URL, CHAVE, relogio=RelogioFalso())
    pedidas: list[UUID] = []

    async def provedor(loja_id: UUID) -> ClienteMercadoPhone | None:
        return http

    async def regras(loja_id: UUID) -> RegrasCadastroErp:
        pedidas.append(loja_id)
        return PADRAO

    await ConferenciaItemMercadoPhone(conexoes, provedor, regras).conferir(
        outra_loja, local("TESTE-A")
    )
    assert pedidas == [outra_loja]


async def test_item_sem_preco_no_erp_fica_nao_conferido() -> None:
    mcp = McpFalso({4: [item(7, sku="TESTE-A", preco=0)]})
    r = await (await montar(mcp)).conferir(LOJA, local("TESTE-A"))
    assert r.situacao is SituacaoAoVivo.NAO_CONFERIDO


async def test_item_deixou_de_ser_celular_pela_regra_da_loja_fica_nao_conferido() -> None:
    mcp = McpFalso({4: [item(7, sku="TESTE-A")]})
    regras = replace(PADRAO, ignorados=frozenset({7}))
    r = await (await montar(mcp, regras=regras)).conferir(LOJA, local("TESTE-A"))
    assert r.situacao is SituacaoAoVivo.NAO_CONFERIDO


async def test_item_que_passou_para_outra_loja_nao_e_desta_loja() -> None:
    mcp = McpFalso({4: [item(7, sku="TESTE-A", obs="Loja B")]})
    r = await (await montar(mcp)).conferir(LOJA, local("TESTE-A"))
    assert r.situacao is SituacaoAoVivo.INDISPONIVEL


async def test_marca_vem_da_linha_local_sem_chamar_list_brands() -> None:
    mcp = McpFalso({4: [item(7, sku="TESTE-A", modelo="GALAXY S24", marca_id=502)]})

    r = await (await montar(mcp)).conferir(LOJA, local("TESTE-A", "Samsung", "Galaxy S24"))

    assert r.linha is not None and r.linha.modelo.marca == "Samsung"
    assert [n for n, _ in mcp.chamadas] == ["list_inventory"]


@pytest.mark.parametrize("conexao", [None, "inativa"])
async def test_sem_conexao_ativa_nem_chama_o_erp(conexao: object) -> None:
    mcp = McpFalso({4: [item(7, sku="TESTE-A")]})
    if conexao == "inativa":
        conexao = ConexaoErp(loja_id=LOJA, system_unit_id=4, ativo=False)

    r = await (await montar(mcp, conexao=conexao)).conferir(LOJA, local("TESTE-A"))  # type: ignore[arg-type]

    assert r.situacao is SituacaoAoVivo.NAO_CONFERIDO
    assert mcp.chamadas == []


async def test_sem_chave_do_servidor_nao_confere() -> None:
    mcp = McpFalso({4: [item(7, sku="TESTE-A")]})

    r = await (await montar(mcp, cliente=False)).conferir(LOJA, local("TESTE-A"))

    assert r.situacao is SituacaoAoVivo.NAO_CONFERIDO
    assert mcp.chamadas == []


async def test_erp_com_erro_5xx_levanta_estoque_indisponivel() -> None:
    class Fora(McpFalso):
        def __call__(self, request: httpx.Request) -> httpx.Response:
            if b"tools/call" in request.content:
                return httpx.Response(503)
            return super().__call__(request)

    with pytest.raises(EstoqueIndisponivel) as exc:
        await (await montar(Fora({4: []}))).conferir(LOJA, local("TESTE-A"))
    assert isinstance(exc.value, MercadoPhoneIndisponivel)


async def test_timeout_de_rede_levanta_estoque_indisponivel() -> None:
    class Lento(McpFalso):
        def __call__(self, request: httpx.Request) -> httpx.Response:
            if b"tools/call" in request.content:
                raise httpx.ReadTimeout("lento", request=request)
            return super().__call__(request)

    with pytest.raises(EstoqueIndisponivel):
        await (await montar(Lento({4: []}))).conferir(LOJA, local("TESTE-A"))
