"""Clientes do Mercado Phone (MCP) por loja (spec 025).

Cada loja fala com o ERP com a chave DELA, guardada cifrada no banco. A credencial e lida a cada
uso (trocar a chave no painel vale na proxima chamada, sem reiniciar nada); o cliente e
reaproveitado enquanto a credencial for a mesma (cache LRU por `(loja_id, sha256(credencial))`).
Um unico `httpx.AsyncClient` serve o processo inteiro.
"""

from __future__ import annotations

import hashlib
import logging
import weakref
from collections import OrderedDict
from collections.abc import Callable
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.cripto.fernet import CofreFernet
from app.adapters.outbound.db.cadastro_erp import RepositorioCadastroErpSql
from app.adapters.outbound.db.credencial_erp import RepositorioCredencialErpSql
from app.adapters.outbound.mercadophone.cliente import (
    ClienteMercadoPhone,
    MercadoPhoneCredencialInvalida,
    ProvedorCliente,
)
from app.adapters.outbound.mercadophone.fonte import FonteEstoqueMercadoPhone
from app.application.config.credencial_erp import (
    CofreIndisponivel,
    CofreSegredos,
    CredencialIlegivel,
    RepositorioCredencialErp,
)
from app.domain.cadastro_erp import RegrasCadastroErp
from app.domain.credencial_erp import CredencialMercadoPhone, TipoCredencial
from app.infra.settings import Settings, get_settings

log = logging.getLogger(__name__)

MAX_ENTRADAS_PADRAO = 256

AbrirRepositorio = Callable[[AsyncSession, CofreSegredos], RepositorioCredencialErp]


class _ClienteChaveIlegivel(ClienteMercadoPhone):
    """Cliente de uma loja cuja chave guardada nao abre (chave mestra trocada, dado corrompido):
    toda chamada (a paginacao tambem passa por `chamar`) falha como chave recusada, sem rede.
    So colar a chave de novo resolve."""

    async def chamar(
        self, ferramenta: str, argumentos: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        raise _recusada()


def _recusada() -> MercadoPhoneCredencialInvalida:
    return MercadoPhoneCredencialInvalida(
        "a chave guardada desta loja nao pode ser lida", codigo="credencial_ilegivel"
    )


def _impressao(credencial: CredencialMercadoPhone) -> str:
    bruto = f"{credencial.tipo.value}:{credencial.valor}".encode()
    return hashlib.sha256(bruto).hexdigest()


class ClientesMercadoPhonePorLoja:
    """`ProvedorCliente`: o `ClienteMercadoPhone` da loja, ou None se ela nao colou a chave."""

    def __init__(
        self,
        fabrica_sessao: async_sessionmaker[AsyncSession],
        cofre: CofreSegredos,
        http: httpx.AsyncClient,
        *,
        url: str | None = None,
        max_entradas: int = MAX_ENTRADAS_PADRAO,
        abrir_repositorio: AbrirRepositorio = RepositorioCredencialErpSql,
    ) -> None:
        self._fabrica_sessao = fabrica_sessao
        self._cofre = cofre
        self._http = http
        self._url = url
        self._max = max_entradas
        self._abrir = abrir_repositorio
        self._cache: OrderedDict[tuple[UUID, str], ClienteMercadoPhone] = OrderedDict()
        self._avisou_cofre = False

    async def para_loja(self, loja_id: UUID) -> ClienteMercadoPhone | None:
        """Le a credencial da loja (sessao propria e curta) e devolve o cliente dela.

        - sem chave, ou sem chave mestra no servidor: None (ERP desligado para a loja);
        - chave que nao abre: um cliente que recusa tudo (o painel pede para colar de novo).
        """
        try:
            async with self._fabrica_sessao() as sessao:
                credencial = await self._abrir(sessao, self._cofre).obter(loja_id)
        except CofreIndisponivel:
            self._avisar_cofre_indisponivel()
            return None
        except CredencialIlegivel:
            return _ClienteChaveIlegivel(self._http, self._url or _url_padrao())
        if credencial is None:
            return None
        return self._do_cache(loja_id, credencial)

    def _do_cache(self, loja_id: UUID, credencial: CredencialMercadoPhone) -> ClienteMercadoPhone:
        chave = (loja_id, _impressao(credencial))
        cliente = self._cache.get(chave)
        if cliente is not None:
            self._cache.move_to_end(chave)
            return cliente
        # a loja trocou a chave: o cliente antigo (e a sessao MCP dele) nao serve mais
        for antiga in [k for k in self._cache if k[0] == loja_id]:
            del self._cache[antiga]
        cliente = ClienteMercadoPhone(
            self._http,
            self._url or _url_padrao(),
            credencial.valor,
            via_header=credencial.tipo is TipoCredencial.CHAVE,
        )
        self._cache[chave] = cliente
        while len(self._cache) > self._max:
            self._cache.popitem(last=False)
        return cliente

    def _avisar_cofre_indisponivel(self) -> None:
        if self._avisou_cofre:
            return
        self._avisou_cofre = True
        log.error(
            "ERP desligado para todas as lojas: CHAVE_MESTRA_SEGREDOS ausente ou invalida no "
            "servidor (as chaves por loja nao podem ser lidas)"
        )


def _url_padrao() -> str:
    return get_settings().mercadophone_mcp_url


class FontesErpMercadoPhone:
    """`FontesErpPorLoja` e `FontesTaxasPorLoja` de um `ProvedorCliente`: a fonte da loja ou None.

    A mesma fonte le o estoque e as formas de pagamento com as taxas da maquininha (spec 038).
    """

    def __init__(self, provedor: ProvedorCliente) -> None:
        self._provedor = provedor

    async def para_loja(self, loja_id: UUID) -> FonteEstoqueMercadoPhone | None:
        cliente = await self._provedor(loja_id)
        if cliente is None:
            return None
        return FonteEstoqueMercadoPhone(cliente)


class RegrasCadastroPorFabrica:
    """Regras de cadastro da loja lidas numa sessao curta (spec 042).

    Mesma ideia da credencial: a conferencia ao vivo roda no meio do turno do agente, entao a
    leitura das regras nao usa (nem suja) a sessao do turno. Lida a cada uso: classificar ou
    confirmar na tela vale na conferencia seguinte.
    """

    def __init__(self, fabrica_sessao: async_sessionmaker[AsyncSession]) -> None:
        self._fabrica_sessao = fabrica_sessao

    async def __call__(self, loja_id: UUID) -> RegrasCadastroErp:
        async with self._fabrica_sessao() as sessao:
            return await RepositorioCadastroErpSql(sessao).obter_regras(loja_id)


_POR_FABRICA: weakref.WeakKeyDictionary[Any, ClientesMercadoPhonePorLoja] = (
    weakref.WeakKeyDictionary()
)
_HTTP: dict[str, httpx.AsyncClient] = {}


def clientes_por_loja(
    fabrica_sessao: async_sessionmaker[AsyncSession], settings: Settings | None = None
) -> ClientesMercadoPhonePorLoja:
    """Um `ClientesMercadoPhonePorLoja` por fabrica de sessoes (compartilha o cache no processo)."""
    existente = _POR_FABRICA.get(fabrica_sessao)
    if existente is not None:
        return existente
    settings = settings or get_settings()
    if "cliente" not in _HTTP:
        _HTTP["cliente"] = httpx.AsyncClient()
    clientes = ClientesMercadoPhonePorLoja(
        fabrica_sessao,
        CofreFernet(settings.chave_mestra_segredos),
        _HTTP["cliente"],
        url=settings.mercadophone_mcp_url,
    )
    _POR_FABRICA[fabrica_sessao] = clientes
    return clientes
