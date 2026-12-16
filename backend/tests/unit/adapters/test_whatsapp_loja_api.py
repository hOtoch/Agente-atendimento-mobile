"""Rotas do WhatsApp da loja (spec 051): status com numero, conectar e desvincular.

Sem rede nem banco: lojas em memoria e gateway falso. O admin geral e o vendedor usam a
autorizacao de verdade (`autenticacao_real`).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from uuid import UUID

import httpx
import pytest

from app.application.auth.admin import GerirAdmins
from app.application.auth.memoria import MemoriaSessoes, MemoriaUsuarios, SenhaSemHash
from app.application.config.memoria import MemoriaLojas
from app.application.whatsapp import ErroGateway, EstadoConexao, QrWhatsApp
from app.domain.acesso import Papel
from app.infra.dependencias import (
    get_lojas,
    get_sessoes,
    get_usuarios_da_autorizacao,
    get_whatsapp_gateway,
)
from app.main import app

pytestmark = pytest.mark.autenticacao_real

QR = "data:image/png;base64,AAAA"


class GatewayFalso:
    def __init__(self) -> None:
        self.estado = EstadoConexao.DESCONECTADO
        self.numero: str | None = "5511987654321"
        self.fora = False
        self.chamadas_numero = 0
        self.desconectadas: list[UUID] = []

    def _checar(self) -> None:
        if self.fora:
            raise ErroGateway("fora do ar", status=502)

    async def criar_instancia(self, loja_id: UUID) -> None:
        self._checar()
        self.estado = EstadoConexao.CONECTANDO

    async def obter_qr(self, loja_id: UUID) -> QrWhatsApp:
        return QrWhatsApp(qr_base64=QR, status=EstadoConexao.CONECTANDO)

    async def status_conexao(self, loja_id: UUID) -> EstadoConexao:
        self._checar()
        return self.estado

    async def numero_conectado(self, loja_id: UUID) -> str | None:
        self.chamadas_numero += 1
        return self.numero

    async def desconectar(self, loja_id: UUID) -> None:
        self._checar()
        self.desconectadas.append(loja_id)
        self.estado = EstadoConexao.DESCONECTADO


@dataclass
class Ambiente:
    cliente: httpx.AsyncClient
    sessoes: MemoriaSessoes
    usuarios: MemoriaUsuarios
    gateway: GatewayFalso
    lojas: MemoriaLojas
    loja: UUID
    _cookies: dict[str, str] = field(default_factory=dict)

    async def como_gerente(self) -> dict[str, str]:
        token = await self.sessoes.criar(_USUARIO, self.loja, Papel.GERENTE, None)
        return {"sessao": token}

    async def como_vendedor(self) -> dict[str, str]:
        token = await self.sessoes.criar(_USUARIO, self.loja, Papel.VENDEDOR, _USUARIO)
        return {"sessao": token}

    async def como_admin(self) -> dict[str, str]:
        gerir = GerirAdmins(self.usuarios, SenhaSemHash(), self.sessoes)
        conta = await gerir.criar("adm@x.com")
        return {"sessao": await self.sessoes.criar(conta.usuario.id, None)}

    def url(self, rota: str) -> str:
        return f"/lojas/{self.loja}/whatsapp/{rota}"


_USUARIO = UUID("00000000-0000-4000-8000-0000000000aa")


@pytest.fixture
async def ambiente() -> AsyncIterator[Ambiente]:
    sessoes, usuarios, lojas, gateway = (
        MemoriaSessoes(),
        MemoriaUsuarios(),
        MemoriaLojas(),
        GatewayFalso(),
    )
    loja = await lojas.criar("Loja Teste")
    app.dependency_overrides[get_sessoes] = lambda: sessoes
    app.dependency_overrides[get_usuarios_da_autorizacao] = lambda: usuarios
    app.dependency_overrides[get_lojas] = lambda: lojas
    app.dependency_overrides[get_whatsapp_gateway] = lambda: gateway
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield Ambiente(c, sessoes, usuarios, gateway, lojas, loja)
    app.dependency_overrides.clear()


async def test_admin_geral_conecta_e_recebe_o_qr(ambiente: Ambiente) -> None:
    """Regressao de 2026-12-16: o admin geral, logado numa loja de cliente em producao, nao
    conseguia conectar o WhatsApp (a rota recusava a escrita dele com 403) e ficava sem QR."""
    r = await ambiente.cliente.post(ambiente.url("conectar"), cookies=await ambiente.como_admin())
    assert r.status_code == 200, r.text
    assert r.json() == {"status": "conectando", "qr_base64": QR}


async def test_gerente_conecta(ambiente: Ambiente) -> None:
    r = await ambiente.cliente.post(ambiente.url("conectar"), cookies=await ambiente.como_gerente())
    assert r.status_code == 200
    assert r.json()["qr_base64"] == QR


@pytest.mark.parametrize(
    ("metodo", "rota"),
    [("GET", "status"), ("POST", "conectar"), ("POST", "desvincular")],
)
async def test_vendedor_recebe_403(ambiente: Ambiente, metodo: str, rota: str) -> None:
    r = await ambiente.cliente.request(
        metodo, ambiente.url(rota), cookies=await ambiente.como_vendedor()
    )
    assert r.status_code == 403


async def test_status_conectado_traz_o_numero(ambiente: Ambiente) -> None:
    ambiente.gateway.estado = EstadoConexao.CONECTADO
    r = await ambiente.cliente.get(ambiente.url("status"), cookies=await ambiente.como_gerente())
    assert r.status_code == 200
    assert r.json() == {"status": "conectado", "numero": "5511987654321"}


@pytest.mark.parametrize(
    ("estado", "valor"),
    [
        (EstadoConexao.CONECTANDO, "conectando"),
        (EstadoConexao.DESCONECTADO, "desconectado"),
        (EstadoConexao.INEXISTENTE, "inexistente"),
    ],
)
async def test_status_sem_conexao_tem_numero_nulo_sem_consultar_o_numero(
    ambiente: Ambiente, estado: EstadoConexao, valor: str
) -> None:
    ambiente.gateway.estado = estado
    r = await ambiente.cliente.get(ambiente.url("status"), cookies=await ambiente.como_admin())
    assert r.status_code == 200
    assert r.json() == {"status": valor, "numero": None}
    assert ambiente.gateway.chamadas_numero == 0


async def test_status_de_loja_inexistente_e_404(ambiente: Ambiente) -> None:
    ambiente.lojas.nomes.clear()
    r = await ambiente.cliente.get(ambiente.url("status"), cookies=await ambiente.como_admin())
    assert r.status_code == 404


async def test_desvincular_devolve_desconectado(ambiente: Ambiente) -> None:
    ambiente.gateway.estado = EstadoConexao.CONECTADO
    r = await ambiente.cliente.post(
        ambiente.url("desvincular"), cookies=await ambiente.como_gerente()
    )
    assert r.status_code == 200
    assert r.json() == {"status": "desconectado", "numero": None}
    assert ambiente.gateway.desconectadas == [ambiente.loja]


async def test_admin_geral_desvincula(ambiente: Ambiente) -> None:
    r = await ambiente.cliente.post(
        ambiente.url("desvincular"), cookies=await ambiente.como_admin()
    )
    assert r.status_code == 200
    assert ambiente.gateway.desconectadas == [ambiente.loja]


async def test_desvincular_loja_inexistente_e_404(ambiente: Ambiente) -> None:
    ambiente.lojas.nomes.clear()
    r = await ambiente.cliente.post(
        ambiente.url("desvincular"), cookies=await ambiente.como_admin()
    )
    assert r.status_code == 404
    assert ambiente.gateway.desconectadas == []


async def test_desvincular_com_evolution_fora_e_502(ambiente: Ambiente) -> None:
    ambiente.gateway.fora = True
    r = await ambiente.cliente.post(
        ambiente.url("desvincular"), cookies=await ambiente.como_gerente()
    )
    assert r.status_code == 502
