"""Conversas por papel (spec 046): recorte, 404, assumir pelo login e SSE do vendedor.

App real, Postgres isolado, autorizacao de verdade (sessao em memoria com cookie).
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.auth.usuarios import RepositorioUsuariosSql
from app.adapters.outbound.barramento.memoria import BarramentoEmMemoria
from app.adapters.outbound.barramento.painel import topico_painel
from app.adapters.outbound.db.config import RepositorioLojasSql
from app.adapters.outbound.db.models import Conversa, Lead, UsuarioRow, Vendedor
from app.application.auth.memoria import MemoriaSessoes
from app.domain.acesso import Papel
from app.infra.dependencias import get_agendar, get_barramento, get_session, get_sessoes
from app.main import app
from tests.integration.conftest import aplicar_migrations

pytestmark = [pytest.mark.integration, pytest.mark.autenticacao_real]


class Ambiente:
    def __init__(
        self,
        factory: async_sessionmaker[AsyncSession],
        sessoes: MemoriaSessoes,
        barramento: BarramentoEmMemoria,
        loja: UUID,
    ) -> None:
        self.factory = factory
        self.sessoes = sessoes
        self.barramento = barramento
        self.loja = loja

    async def vendedor(self, nome: str) -> UUID:
        async with self.factory() as s:
            v = Vendedor(loja_id=self.loja, nome=nome)
            s.add(v)
            await s.commit()
            return v.id

    async def lead(
        self,
        telefone: str,
        *,
        dono: str = "ia",
        vendedor_id: UUID | None = None,
        canal: str = "whatsapp",
    ) -> UUID:
        async with self.factory() as s:
            lead = Lead(
                loja_id=self.loja,
                telefone=telefone,
                canal=canal,
                etapa="novo_contato",
                dono=dono,
                vendedor_id=vendedor_id,
            )
            s.add(lead)
            await s.flush()
            s.add(Conversa(loja_id=self.loja, lead_id=lead.id, canal=canal))
            await s.commit()
            return lead.id

    async def login_vendedor(self, vendedor_id: UUID, email: str) -> httpx.AsyncClient:
        async with self.factory() as s:
            u = await RepositorioUsuariosSql(s).criar(
                self.loja,
                email,
                "h",
                senha_provisoria=False,
                papel=Papel.VENDEDOR,
                vendedor_id=vendedor_id,
            )
            await s.commit()
        token = await self.sessoes.criar(u.id, self.loja, Papel.VENDEDOR, vendedor_id)
        return self._cliente(token)

    async def login_gerente(
        self, email: str = "ger@x.com", *, nome: str | None = "Carlos"
    ) -> tuple[httpx.AsyncClient, UUID]:
        async with self.factory() as s:
            u = await RepositorioUsuariosSql(s).criar(
                self.loja, email, "h", senha_provisoria=False, papel=Papel.GERENTE, nome=nome
            )
            await s.commit()
        # a sessao do gerente guarda vendedor_id nulo, como no login real
        token = await self.sessoes.criar(u.id, self.loja, Papel.GERENTE, None)
        return self._cliente(token), u.id

    async def login_admin(self) -> httpx.AsyncClient:
        async with self.factory() as s:
            admin = await RepositorioUsuariosSql(s).criar_admin("adm@x.com", "h")
            await s.commit()
        return self._cliente(await self.sessoes.criar(admin.id, None))

    def _cliente(self, token: str) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://t",
            cookies={"sessao": token},
        )


@pytest.fixture
async def amb(db_url: str) -> AsyncIterator[Ambiente]:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        loja = await RepositorioLojasSql(s).criar("Loja Papeis")
        await s.commit()
    sessoes = MemoriaSessoes()
    barramento = BarramentoEmMemoria()

    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            try:
                yield s
            except BaseException:
                await s.rollback()
                raise

    async def _agendar(_: UUID) -> None:
        return None

    app.dependency_overrides[get_session] = _sessao
    app.dependency_overrides[get_sessoes] = lambda: sessoes
    app.dependency_overrides[get_barramento] = lambda: barramento
    app.dependency_overrides[get_agendar] = lambda: _agendar
    yield Ambiente(factory, sessoes, barramento, loja)
    app.dependency_overrides.clear()
    await engine.dispose()


async def _cenario(amb: Ambiente) -> dict[str, UUID]:
    carla, bia = await amb.vendedor("Carla"), await amb.vendedor("Bia")
    return {
        "carla": carla,
        "bia": bia,
        "da_carla": await amb.lead("1", dono="vendedor", vendedor_id=carla),
        "da_bia": await amb.lead("2", dono="vendedor", vendedor_id=bia),
        "da_ia": await amb.lead("3"),
        "aguardando": await amb.lead("4", dono="vendedor"),
    }


def _ids(r: httpx.Response) -> set[str]:
    return {c["id"] for col in r.json()["etapas"] for c in col["leads"]}


# --- recorte e 404 ----------------------------------------------------------------------------


async def test_listar_recorta_para_o_vendedor(amb: Ambiente) -> None:
    x = await _cenario(amb)
    carla = await amb.login_vendedor(x["carla"], "carla@x.com")
    async with carla:
        r = await carla.get(f"/lojas/{amb.loja}/leads")

    assert r.status_code == 200
    assert _ids(r) == {str(x["da_carla"]), str(x["da_ia"]), str(x["aguardando"])}


async def test_gerente_e_admin_veem_todas(amb: Ambiente) -> None:
    x = await _cenario(amb)
    todos = {str(x[k]) for k in ("da_carla", "da_bia", "da_ia", "aguardando")}
    gerente, _ = await amb.login_gerente()
    admin = await amb.login_admin()
    async with gerente, admin:
        assert _ids(await gerente.get(f"/lojas/{amb.loja}/leads")) == todos
        assert _ids(await admin.get(f"/lojas/{amb.loja}/leads")) == todos
        assert (await gerente.get(f"/lojas/{amb.loja}/leads/{x['da_bia']}")).status_code == 200


async def test_detalhe_de_outro_vendedor_404(amb: Ambiente) -> None:
    x = await _cenario(amb)
    carla = await amb.login_vendedor(x["carla"], "carla@x.com")
    base = f"/lojas/{amb.loja}/leads/{x['da_bia']}"
    async with carla:
        assert (await carla.get(base)).status_code == 404
        assert (await carla.get(f"{base}/rastro")).status_code == 404
        assert (await carla.post(f"{base}/assumir", json={})).status_code == 404
        assert (await carla.post(f"{base}/devolver")).status_code == 404
        assert (await carla.post(f"{base}/mensagens", json={"texto": "oi"})).status_code == 404
        assert (
            await carla.post(f"{base}/etapa", json={"etapa": "com_o_vendedor"})
        ).status_code == 404
        # reset e so do gerente
        assert (await carla.delete(base)).status_code == 403
        # as dela abrem
        propria = f"/lojas/{amb.loja}/leads/{x['da_carla']}"
        assert (await carla.get(propria)).status_code == 200
        assert (await carla.get(f"{propria}/rastro")).status_code == 200
    async with amb.factory() as s:
        lead = await s.get(Lead, x["da_bia"])
        assert (lead.dono, lead.vendedor_id) == ("vendedor", x["bia"])  # type: ignore[union-attr]


# --- assumir ----------------------------------------------------------------------------------


async def test_vendedor_assume_como_ele_mesmo(amb: Ambiente) -> None:
    x = await _cenario(amb)
    carla = await amb.login_vendedor(x["carla"], "carla@x.com")
    async with carla:
        # o corpo manda a Bia: numa sessao de loja o campo e ignorado
        r = await carla.post(
            f"/lojas/{amb.loja}/leads/{x['da_ia']}/assumir", json={"vendedor_id": str(x["bia"])}
        )
        assert r.status_code == 200
        assert r.json()["dono"] == f"vendedor:{x['carla']}"
        assert r.json()["vendedor_nome"] == "Carla"
        # sem corpo nenhum tambem
        r = await carla.post(f"/lojas/{amb.loja}/leads/{x['aguardando']}/assumir", json={})
        assert r.status_code == 200
        assert r.json()["vendedor_id"] == str(x["carla"])


async def test_gerente_sem_vinculo_ganha_vendedor_com_zero_por_cento(amb: Ambiente) -> None:
    x = await _cenario(amb)
    gerente, usuario = await amb.login_gerente(nome="Carlos")
    async with gerente:
        r = await gerente.post(f"/lojas/{amb.loja}/leads/{x['da_ia']}/assumir", json={})
        assert r.status_code == 200
        card = r.json()
        assert card["vendedor_nome"] == "Carlos"
        assert card["dono"] == f"vendedor:{card['vendedor_id']}"

        async with amb.factory() as s:
            login = await s.get(UsuarioRow, usuario)
            assert str(login.vendedor_id) == card["vendedor_id"]  # type: ignore[union-attr]
            v = await s.get(Vendedor, login.vendedor_id)  # type: ignore[union-attr]
            assert (v.nome, v.peso_percentual, v.ativo, v.loja_id) == (  # type: ignore[union-attr]
                "Carlos",
                0,
                True,
                amb.loja,
            )

        # a segunda vez usa o mesmo vendedor, mesmo com a sessao ainda sem o vinculo
        r2 = await gerente.post(f"/lojas/{amb.loja}/leads/{x['aguardando']}/assumir", json={})
        assert r2.status_code == 200
        assert r2.json()["vendedor_id"] == card["vendedor_id"]
        async with amb.factory() as s:
            nomes = (
                await s.execute(select(Vendedor.nome).where(Vendedor.loja_id == amb.loja))
            ).scalars()
            assert sorted(nomes) == ["Bia", "Carla", "Carlos"]


async def test_gerente_sem_nome_vira_vendedor_gerente(amb: Ambiente) -> None:
    x = await _cenario(amb)
    gerente, _ = await amb.login_gerente(nome=None)
    async with gerente:
        r = await gerente.post(f"/lojas/{amb.loja}/leads/{x['da_ia']}/assumir", json={})
    assert r.json()["vendedor_nome"] == "Gerente"


async def test_gerente_responde_na_conversa_que_assumiu(amb: Ambiente) -> None:
    # canal sem adaptador (instagram): a mensagem e gravada sem sair para a rede
    lead = await amb.lead("ig-1", canal="instagram")
    gerente, _ = await amb.login_gerente()
    async with gerente:
        base = f"/lojas/{amb.loja}/leads/{lead}"
        await gerente.post(f"{base}/assumir", json={})
        r = await gerente.post(f"{base}/mensagens", json={"texto": "Oi, tudo bem?"})
        assert r.status_code == 201


# --- SSE --------------------------------------------------------------------------------------


async def test_vendedor_nao_recebe_pelo_sse_o_conteudo_de_conversa_alheia(amb: Ambiente) -> None:
    x = await _cenario(amb)
    carla = await amb.login_vendedor(x["carla"], "carla@x.com")
    topico = topico_painel(amb.loja)

    def msg(lead: UUID) -> dict[str, object]:
        return {"evento": "MensagemNova", "lead_id": str(lead), "texto": "segredo"}

    async def ler() -> list[str]:
        async with carla.stream("GET", f"/lojas/{amb.loja}/eventos") as r:
            assert r.status_code == 200
            return [linha async for linha in r.aiter_lines()]

    async with carla:
        tarefa = asyncio.create_task(ler())
        await asyncio.sleep(0.3)
        await amb.barramento.publicar(topico, msg(x["da_bia"]))
        await amb.barramento.publicar(topico, msg(x["da_carla"]))
        await amb.barramento.publicar(
            topico, {"evento": "DonoMudou", "lead_id": str(x["da_bia"]), "dono": "ia"}
        )
        await amb.barramento.publicar(topico, msg(x["da_ia"]))
        await asyncio.sleep(0.2)
        amb.barramento.fechar(topico)
        linhas = await asyncio.wait_for(tarefa, 5)

    eventos: list[dict[str, Any]] = [json.loads(ln[5:]) for ln in linhas if ln.startswith("data:")]
    assert [(e["evento"], e["lead_id"]) for e in eventos] == [
        ("MensagemNova", str(x["da_carla"])),
        ("DonoMudou", str(x["da_bia"])),
        ("MensagemNova", str(x["da_ia"])),
    ]


async def test_gerente_recebe_tudo_pelo_sse(amb: Ambiente) -> None:
    x = await _cenario(amb)
    gerente, _ = await amb.login_gerente()
    topico = topico_painel(amb.loja)

    async def ler() -> list[str]:
        async with gerente.stream("GET", f"/lojas/{amb.loja}/eventos") as r:
            return [linha async for linha in r.aiter_lines()]

    async with gerente:
        tarefa = asyncio.create_task(ler())
        await asyncio.sleep(0.3)
        await amb.barramento.publicar(
            topico, {"evento": "MensagemNova", "lead_id": str(x["da_bia"]), "texto": "oi"}
        )
        await asyncio.sleep(0.2)
        amb.barramento.fechar(topico)
        linhas = await asyncio.wait_for(tarefa, 5)

    assert len([ln for ln in linhas if ln.startswith("data:")]) == 1


async def test_gerente_nao_recebe_pelo_sse_o_conteudo_do_simulador(amb: Ambiente) -> None:
    """Spec 057: conversa de webchat (Simulador) nao chega ao painel, nem ao gerente."""
    await _cenario(amb)
    async with amb.factory() as s:
        lead = Lead(loja_id=amb.loja, telefone="sessao-sim", canal="webchat", dono="ia")
        s.add(lead)
        await s.commit()
        simulador = lead.id
    gerente, _ = await amb.login_gerente()
    topico = topico_painel(amb.loja)

    async def ler() -> list[str]:
        async with gerente.stream("GET", f"/lojas/{amb.loja}/eventos") as r:
            return [linha async for linha in r.aiter_lines()]

    async with gerente:
        tarefa = asyncio.create_task(ler())
        await asyncio.sleep(0.3)
        await amb.barramento.publicar(
            topico, {"evento": "MensagemNova", "lead_id": str(simulador), "texto": "oi"}
        )
        await asyncio.sleep(0.2)
        amb.barramento.fechar(topico)
        linhas = await asyncio.wait_for(tarefa, 5)

    assert [ln for ln in linhas if ln.startswith("data:")] == []
