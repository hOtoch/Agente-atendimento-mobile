"""Fabrica de clientes do Mercado Phone por loja (spec 025): chave da loja, cache por hash."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest

from app.adapters.outbound.mercadophone.cliente import ClienteMercadoPhone
from app.adapters.outbound.mercadophone.fonte import FonteEstoqueMercadoPhone
from app.application.config.credencial_erp import CofreIndisponivel, CredencialIlegivel
from app.application.estoque_erp import ErpChaveRecusada
from app.domain.credencial_erp import CredencialMercadoPhone, TipoCredencial
from app.infra import mercadophone
from app.infra.mercadophone import ClientesMercadoPhonePorLoja, FontesErpMercadoPhone
from tests.mercadophone_falso import URL, McpFalso, item

TOKEN_A = CredencialMercadoPhone(TipoCredencial.TOKEN_LINK, "mpl_lojaA12345segredo")
TOKEN_B = CredencialMercadoPhone(TipoCredencial.TOKEN_LINK, "mpl_lojaB67890segredo")
CHAVE_C = CredencialMercadoPhone(TipoCredencial.CHAVE, "mpk_lojaC13579segredo")


class RepoFalso:
    def __init__(self) -> None:
        self.dados: dict[UUID, CredencialMercadoPhone | Exception] = {}
        self.leituras = 0

    async def obter(self, loja_id: UUID) -> CredencialMercadoPhone | None:
        self.leituras += 1
        valor = self.dados.get(loja_id)
        if isinstance(valor, Exception):
            raise valor
        return valor


class Ambiente:
    def __init__(self, **kw: Any) -> None:
        self.mcp = McpFalso({4: [item(1)]}, lojas_da_chave=[4])
        self.requisicoes: list[httpx.Request] = []
        self.repo = RepoFalso()
        self.sessoes_abertas = 0

        def tratar(request: httpx.Request) -> httpx.Response:
            self.requisicoes.append(request)
            return self.mcp(request)

        http = httpx.AsyncClient(transport=httpx.MockTransport(tratar))

        @asynccontextmanager
        async def fabrica() -> AsyncIterator[object]:
            self.sessoes_abertas += 1
            yield object()

        self.clientes = ClientesMercadoPhonePorLoja(
            fabrica,  # type: ignore[arg-type]
            object(),  # type: ignore[arg-type]
            http,
            url=URL,
            abrir_repositorio=lambda sessao, cofre: self.repo,
            **kw,
        )

    async def listar_lojas(self, loja_id: UUID) -> httpx.Request:
        cliente = await self.clientes.para_loja(loja_id)
        assert cliente is not None
        await cliente.chamar("list_my_stores", {})
        return self.requisicoes[-1]


@pytest.fixture
def amb() -> Ambiente:
    return Ambiente()


async def test_loja_sem_chave_devolve_none(amb: Ambiente) -> None:
    assert await amb.clientes.para_loja(uuid4()) is None
    assert amb.requisicoes == []


async def test_cada_loja_usa_a_sua_chave(amb: Ambiente) -> None:
    loja_a, loja_b = uuid4(), uuid4()
    amb.repo.dados = {loja_a: TOKEN_A, loja_b: TOKEN_B}

    req_a = await amb.listar_lojas(loja_a)
    req_b = await amb.listar_lojas(loja_b)

    assert req_a.url.params["key"] == TOKEN_A.valor
    assert req_b.url.params["key"] == TOKEN_B.valor
    # nenhuma requisicao da loja A carregou a chave da B (e vice-versa)
    assert all(
        TOKEN_B.valor not in str(r.url) for r in amb.requisicoes if TOKEN_A.valor in str(r.url)
    )


async def test_token_do_link_vai_na_query_e_a_chave_vai_no_header(amb: Ambiente) -> None:
    loja_token, loja_chave = uuid4(), uuid4()
    amb.repo.dados = {loja_token: TOKEN_A, loja_chave: CHAVE_C}

    req_token = await amb.listar_lojas(loja_token)
    req_chave = await amb.listar_lojas(loja_chave)

    assert req_token.url.path.endswith("/mcp/platform/")
    assert req_token.url.params["key"] == TOKEN_A.valor
    assert "x-api-key" not in req_token.headers
    assert req_chave.headers["x-api-key"] == CHAVE_C.valor
    assert "key" not in req_chave.url.params
    assert req_chave.url.path.endswith("/mcp/platform")  # sem a barra final


async def test_mesma_chave_reaproveita_o_cliente_e_le_a_credencial_a_cada_uso(
    amb: Ambiente,
) -> None:
    loja = uuid4()
    amb.repo.dados = {loja: TOKEN_A}
    primeiro = await amb.clientes.para_loja(loja)
    segundo = await amb.clientes.para_loja(loja)
    assert primeiro is segundo
    assert amb.repo.leituras == 2  # a troca vale na proxima chamada: sempre le o banco


async def test_troca_de_chave_gera_cliente_novo(amb: Ambiente) -> None:
    loja = uuid4()
    amb.repo.dados = {loja: TOKEN_A}
    antigo = await amb.clientes.para_loja(loja)

    amb.repo.dados[loja] = TOKEN_B
    req = await amb.listar_lojas(loja)

    novo = await amb.clientes.para_loja(loja)
    assert novo is not antigo
    assert req.url.params["key"] == TOKEN_B.valor


async def test_chave_removida_volta_a_none(amb: Ambiente) -> None:
    loja = uuid4()
    amb.repo.dados = {loja: TOKEN_A}
    assert await amb.clientes.para_loja(loja) is not None
    del amb.repo.dados[loja]
    assert await amb.clientes.para_loja(loja) is None


async def test_cache_lru_descarta_o_mais_antigo() -> None:
    amb = Ambiente(max_entradas=2)
    lojas = [uuid4() for _ in range(3)]
    amb.repo.dados = {lojas[0]: TOKEN_A, lojas[1]: TOKEN_B, lojas[2]: CHAVE_C}
    primeiro = await amb.clientes.para_loja(lojas[0])
    await amb.clientes.para_loja(lojas[1])
    await amb.clientes.para_loja(lojas[2])  # expulsa a loja 0
    assert await amb.clientes.para_loja(lojas[0]) is not primeiro


async def test_credencial_ilegivel_vira_chave_recusada_sem_rede(amb: Ambiente) -> None:
    loja = uuid4()
    amb.repo.dados = {loja: CredencialIlegivel("chave mestra mudou")}

    cliente = await amb.clientes.para_loja(loja)

    assert isinstance(cliente, ClienteMercadoPhone)
    with pytest.raises(ErpChaveRecusada):
        await cliente.chamar("list_my_stores", {})
    with pytest.raises(ErpChaveRecusada):
        await cliente.paginar("list_inventory", {"system_unit_id": 4})
    assert amb.requisicoes == []


async def test_cofre_indisponivel_desliga_o_erp_da_loja_e_loga_uma_vez(
    amb: Ambiente, caplog: pytest.LogCaptureFixture
) -> None:
    loja_a, loja_b = uuid4(), uuid4()
    amb.repo.dados = {loja_a: CofreIndisponivel("x"), loja_b: CofreIndisponivel("x")}

    with caplog.at_level(logging.ERROR, logger=mercadophone.__name__):
        assert await amb.clientes.para_loja(loja_a) is None
        assert await amb.clientes.para_loja(loja_b) is None
        assert await amb.clientes.para_loja(loja_a) is None

    erros = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(erros) == 1
    assert "CHAVE_MESTRA_SEGREDOS" in erros[0].getMessage()


async def test_fontes_por_loja_sem_chave_devolve_none() -> None:
    async def provedor(loja_id: UUID) -> ClienteMercadoPhone | None:
        return None

    assert await FontesErpMercadoPhone(provedor).para_loja(uuid4()) is None


async def test_fontes_por_loja_com_chave_devolve_a_fonte_do_mercado_phone(amb: Ambiente) -> None:
    loja = uuid4()
    amb.repo.dados = {loja: TOKEN_A}
    fonte = await FontesErpMercadoPhone(amb.clientes.para_loja).para_loja(loja)
    assert isinstance(fonte, FonteEstoqueMercadoPhone)
    unidades = await fonte.listar_unidades()
    assert [u.system_unit_id for u in unidades] == [4]
    assert amb.requisicoes[-1].url.params["key"] == TOKEN_A.valor


async def test_fontes_por_loja_tambem_le_as_taxas_do_erp(amb: Ambiente) -> None:
    """Spec 038: a mesma fonte por loja serve a sincronizacao das taxas (`FontesTaxasPorLoja`)."""
    from app.application.taxas_erp import FontesTaxasPorLoja

    loja = uuid4()
    amb.repo.dados = {loja: TOKEN_A}
    fontes: FontesTaxasPorLoja = FontesErpMercadoPhone(amb.clientes.para_loja)
    fonte = await fontes.para_loja(loja)
    assert fonte is not None
    formas = await fonte.ler_formas_pagamento(4)
    assert any(f.nome == "Cartão de Crédito" and f.taxas for f in formas)
