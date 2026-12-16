"""Apontamentos para o vendedor (spec 046, EQ-336): ele aponta e le os da conversa que ve.

A Conversa do painel precisa da lista para mostrar "Apontar erro" e o que ja foi apontado. O
vendedor so recebe/cria apontamento de conversa que `pode_ver_lead` permite (404 senao, sem
revelar que existe); editar, retirar e a tela "Erros apontados" continuam do gerente (403).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from uuid import UUID

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.auth.usuarios import RepositorioUsuariosSql
from app.adapters.outbound.db.config import RepositorioLojasSql
from app.adapters.outbound.db.models import Conversa, Lead, Mensagem, Vendedor
from app.application.auth.memoria import MemoriaSessoes
from app.domain.acesso import Papel
from app.infra.dependencias import get_session, get_sessoes
from app.main import app
from tests.integration.conftest import aplicar_migrations

pytestmark = [pytest.mark.integration, pytest.mark.autenticacao_real]


@dataclass
class Conv:
    conversa: UUID
    msg_ia: UUID


@dataclass
class Amb:
    loja: UUID
    carla: UUID
    bia: UUID
    da_carla: Conv
    da_bia: Conv
    da_ia: Conv
    cookie_carla: dict[str, str]
    cookie_gerente: dict[str, str]
    cliente: httpx.AsyncClient


async def _lead(
    s: AsyncSession, loja: UUID, telefone: str, *, dono: str, vendedor_id: UUID | None
) -> Conv:
    lead = Lead(
        loja_id=loja,
        nome=f"Lead {telefone}",
        telefone=telefone,
        canal="whatsapp",
        dono=dono,
        vendedor_id=vendedor_id,
    )
    s.add(lead)
    await s.flush()
    conversa = Conversa(loja_id=loja, lead_id=lead.id, canal="whatsapp")
    s.add(conversa)
    await s.flush()
    msg = Mensagem(
        loja_id=loja,
        conversa_id=conversa.id,
        canal="whatsapp",
        direcao="saida",
        autor="ia",
        conteudo=f"Resposta da IA para {telefone}",
    )
    s.add(msg)
    await s.flush()
    return Conv(conversa.id, msg.id)


@pytest.fixture
async def amb(db_url: str) -> AsyncIterator[Amb]:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    sessoes = MemoriaSessoes()
    async with factory() as s:
        loja = await RepositorioLojasSql(s).criar("Loja Apontamentos")
        carla, bia = Vendedor(loja_id=loja, nome="Carla"), Vendedor(loja_id=loja, nome="Bia")
        s.add_all([carla, bia])
        await s.flush()
        da_carla = await _lead(s, loja, "1", dono="vendedor", vendedor_id=carla.id)
        da_bia = await _lead(s, loja, "2", dono="vendedor", vendedor_id=bia.id)
        da_ia = await _lead(s, loja, "3", dono="ia", vendedor_id=None)
        usuarios = RepositorioUsuariosSql(s)
        u_carla = await usuarios.criar(
            loja,
            "carla@x.com",
            "h",
            senha_provisoria=False,
            papel=Papel.VENDEDOR,
            vendedor_id=carla.id,
        )
        u_ger = await usuarios.criar(
            loja, "ger@x.com", "h", senha_provisoria=False, papel=Papel.GERENTE
        )
        await s.commit()
    token_carla = await sessoes.criar(u_carla.id, loja, Papel.VENDEDOR, carla.id)
    token_ger = await sessoes.criar(u_ger.id, loja, Papel.GERENTE, None)

    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = _sessao
    app.dependency_overrides[get_sessoes] = lambda: sessoes
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield Amb(
            loja=loja,
            carla=carla.id,
            bia=bia.id,
            da_carla=da_carla,
            da_bia=da_bia,
            da_ia=da_ia,
            cookie_carla={"cookie": f"sessao={token_carla}"},
            cookie_gerente={"cookie": f"sessao={token_ger}"},
            cliente=c,
        )
    app.dependency_overrides.clear()
    await engine.dispose()


async def _apontar(a: Amb, conv: Conv, cookie: dict[str, str]) -> httpx.Response:
    return await a.cliente.post(
        f"/lojas/{a.loja}/apontamentos",
        json={"mensagem_id": str(conv.msg_ia), "correcao": "Resposta certa"},
        headers=cookie,
    )


async def _listar(a: Amb, conversa: UUID | None, cookie: dict[str, str]) -> httpx.Response:
    busca = {} if conversa is None else {"conversa_id": str(conversa)}
    return await a.cliente.get(f"/lojas/{a.loja}/apontamentos", params=busca, headers=cookie)


async def test_vendedor_aponta_e_le_da_conversa_dele(amb: Amb) -> None:
    criado = await _apontar(amb, amb.da_carla, amb.cookie_carla)
    assert criado.status_code == 201, criado.text

    r = await _listar(amb, amb.da_carla.conversa, amb.cookie_carla)

    assert r.status_code == 200, r.text
    assert [i["mensagem_id"] for i in r.json()["itens"]] == [str(amb.da_carla.msg_ia)]


async def test_vendedor_le_da_conversa_da_ia_sem_vendedor(amb: Amb) -> None:
    assert (await _apontar(amb, amb.da_ia, amb.cookie_carla)).status_code == 201
    r = await _listar(amb, amb.da_ia.conversa, amb.cookie_carla)
    assert r.status_code == 200 and r.json()["total"] == 1


async def test_vendedor_nao_recebe_apontamentos_de_conversa_de_outro_vendedor(amb: Amb) -> None:
    # o gerente aponta na conversa da Bia; a Carla nao pode ler nem apontar nela
    assert (await _apontar(amb, amb.da_bia, amb.cookie_gerente)).status_code == 201

    lista = await _listar(amb, amb.da_bia.conversa, amb.cookie_carla)
    apontar = await _apontar(amb, amb.da_bia, amb.cookie_carla)

    assert lista.status_code == 404
    assert apontar.status_code == 404
    assert "Resposta da IA para 2" not in lista.text + apontar.text
    # nada foi criado pela Carla: o gerente ainda ve so o dele
    todos = await _listar(amb, None, amb.cookie_gerente)
    assert todos.json()["total"] == 1


async def test_vendedor_sem_conversa_na_busca_nao_ve_a_lista_da_loja(amb: Amb) -> None:
    assert (await _apontar(amb, amb.da_bia, amb.cookie_gerente)).status_code == 201
    r = await _listar(amb, None, amb.cookie_carla)
    assert r.status_code == 404


async def test_gerente_le_a_lista_inteira_como_sempre(amb: Amb) -> None:
    assert (await _apontar(amb, amb.da_bia, amb.cookie_gerente)).status_code == 201
    assert (await _apontar(amb, amb.da_carla, amb.cookie_gerente)).status_code == 201
    r = await _listar(amb, None, amb.cookie_gerente)
    assert r.status_code == 200 and r.json()["total"] == 2


async def test_vendedor_continua_sem_editar_retirar_nem_ler_regras(amb: Amb) -> None:
    criado = await _apontar(amb, amb.da_carla, amb.cookie_carla)
    ap_id = criado.json()["id"]
    url = f"/lojas/{amb.loja}/apontamentos/{ap_id}"

    editar = await amb.cliente.patch(url, json={"correcao": "x"}, headers=amb.cookie_carla)
    retirar = await amb.cliente.delete(url, headers=amb.cookie_carla)
    regras = await amb.cliente.get(f"/lojas/{amb.loja}/regras-equipe", headers=amb.cookie_carla)

    assert (editar.status_code, retirar.status_code, regras.status_code) == (403, 403, 403)
