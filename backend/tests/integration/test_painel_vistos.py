"""Vistos e pendencia no painel (spec 047, EQ-338): ultima mensagem, visto por login, Nova e
nao vistas, `GET .../pendencias` e o gatilho da atribuicao nos caminhos reais.

App real, Postgres isolado, autorizacao de verdade (sessao em memoria com cookie).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.auth.usuarios import RepositorioUsuariosSql
from app.adapters.outbound.barramento.memoria import BarramentoEmMemoria
from app.adapters.outbound.db.config import RepositorioLojasSql
from app.adapters.outbound.db.models import Conversa, Lead, Mensagem, Vendedor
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

    async def mensagem(self, lead_id: UUID, autor: str, quando: datetime) -> None:
        async with self.factory() as s:
            conversa = (
                await s.execute(text("SELECT id FROM conversas WHERE lead_id = :l"), {"l": lead_id})
            ).scalar_one()
            s.add(
                Mensagem(
                    loja_id=self.loja,
                    conversa_id=conversa,
                    canal="whatsapp",
                    direcao="entrada" if autor == "cliente" else "saida",
                    autor=autor,
                    tipo="texto",
                    conteudo="oi",
                    criado_em=quando,
                )
            )
            await s.commit()

    async def atribuir(
        self, lead_id: UUID, vendedor_id: UUID | None, *, dono: str = "vendedor"
    ) -> None:
        """Muda o vendedor do lead por UPDATE (o gatilho do banco grava a hora da atribuicao)."""
        async with self.factory() as s:
            await s.execute(
                text("UPDATE leads SET vendedor_id = :v, dono = :d WHERE id = :l"),
                {"v": vendedor_id, "d": dono, "l": lead_id},
            )
            await s.commit()

    async def outra_sessao(self, usuario_id: UUID, papel: Papel, vendedor_id: UUID | None):  # type: ignore[no-untyped-def]
        return self._cliente(await self.sessoes.criar(usuario_id, self.loja, papel, vendedor_id))

    async def usuario_do_vendedor(self, vendedor_id: UUID) -> UUID:
        async with self.factory() as s:
            return (
                await s.execute(
                    text("SELECT id FROM usuarios WHERE vendedor_id = :v"), {"v": vendedor_id}
                )
            ).scalar_one()

    async def vistos(self) -> list[tuple[UUID, UUID]]:
        async with self.factory() as s:
            linhas = await s.execute(text("SELECT lead_id, usuario_id FROM leads_vistos"))
            return [(r[0], r[1]) for r in linhas]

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


BASE = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)


def _t(minutos: int) -> datetime:
    return BASE + timedelta(minutes=minutos)


def _cards(r: httpx.Response) -> dict[str, dict]:  # type: ignore[type-arg]
    return {c["id"]: c for col in r.json()["etapas"] for c in col["leads"]}


async def _cards_de(cliente: httpx.AsyncClient, loja: UUID) -> dict[str, dict]:  # type: ignore[type-arg]
    async with cliente:
        r = await cliente.get(f"/lojas/{loja}/leads")
    assert r.status_code == 200, r.text
    return _cards(r)


# --- ultima mensagem ---------------------------------------------------------------------------


async def test_card_traz_ultima_mensagem_em(amb: Ambiente) -> None:
    antigo = await amb.lead("1")  # criado primeiro
    recente = await amb.lead("2")
    sem_msg = await amb.lead("3")
    await amb.mensagem(antigo, "cliente", _t(50))  # o cliente antigo acabou de escrever
    await amb.mensagem(antigo, "ia", _t(51))
    await amb.mensagem(recente, "cliente", _t(10))
    gerente, _ = await amb.login_gerente()

    cards = await _cards_de(gerente, amb.loja)

    assert cards[str(antigo)]["ultima_mensagem_em"].startswith("2026-12-15T09:51")
    assert cards[str(recente)]["ultima_mensagem_em"].startswith("2026-12-15T09:10")
    assert cards[str(sem_msg)]["ultima_mensagem_em"] is None


# --- Nova, nao vistas e visto por login -----------------------------------------------------


async def test_atribuida_e_nunca_aberta_e_nova_e_abrir_apaga_para_o_login(amb: Ambiente) -> None:
    ana = await amb.vendedor("Ana")
    lead = await amb.lead("1")
    celular = await amb.login_vendedor(ana, "ana@x.com")
    await amb.atribuir(lead, ana)
    usuario = await amb.usuario_do_vendedor(ana)
    computador = await amb.outra_sessao(usuario, Papel.VENDEDOR, ana)

    async with celular:
        antes = _cards(await celular.get(f"/lojas/{amb.loja}/leads"))[str(lead)]["pendencia"]
        assert antes["nova"] is True and antes["nao_vistas"] == 0
        r = await celular.post(f"/lojas/{amb.loja}/leads/{lead}/visto")
        assert r.status_code == 204

    # o visto e do login: abrir no celular vale no computador
    depois = (await _cards_de(computador, amb.loja))[str(lead)]["pendencia"]
    assert depois["nova"] is False


async def test_conta_as_mensagens_do_cliente_depois_do_visto(amb: Ambiente) -> None:
    ana = await amb.vendedor("Ana")
    lead = await amb.lead("1")
    await amb.atribuir(lead, ana)
    await amb.mensagem(lead, "cliente", datetime.now(UTC) - timedelta(minutes=5))  # antes do visto
    cliente = await amb.login_vendedor(ana, "ana@x.com")
    async with cliente:
        await cliente.post(f"/lojas/{amb.loja}/leads/{lead}/visto")
        await amb.mensagem(lead, "cliente", datetime.now(UTC) + timedelta(minutes=1))
        await amb.mensagem(lead, "cliente", datetime.now(UTC) + timedelta(minutes=2))
        await amb.mensagem(lead, "ia", datetime.now(UTC) + timedelta(minutes=3))  # IA nao conta
        r = await cliente.get(f"/lojas/{amb.loja}/leads")

    pendencia = _cards(r)[str(lead)]["pendencia"]
    assert pendencia["nao_vistas"] == 2 and pendencia["nova"] is False


async def test_visto_de_outro_login_nao_conta(amb: Ambiente) -> None:
    ana = await amb.vendedor("Ana")
    lead = await amb.lead("1")
    await amb.atribuir(lead, ana)
    gerente, _ = await amb.login_gerente()
    ana_cliente = await amb.login_vendedor(ana, "ana@x.com")
    async with gerente:
        assert (await gerente.post(f"/lojas/{amb.loja}/leads/{lead}/visto")).status_code == 204

    assert (await _cards_de(ana_cliente, amb.loja))[str(lead)]["pendencia"]["nova"] is True


async def test_admin_nao_grava_visto(amb: Ambiente) -> None:
    ana = await amb.vendedor("Ana")
    lead = await amb.lead("1")
    await amb.atribuir(lead, ana)
    admin = await amb.login_admin()
    async with admin:
        r = await admin.post(f"/lojas/{amb.loja}/leads/{lead}/visto")
        cards = _cards(await admin.get(f"/lojas/{amb.loja}/leads"))

    assert r.status_code == 204
    assert await amb.vistos() == []
    assert cards[str(lead)]["pendencia"] == {
        "nova": False,
        "nao_vistas": 0,
        "aguardando_sem_vendedor": False,
        "nova_do_vendedor": False,
    }


async def test_atribuicao_antiga_conta_como_vista(amb: Ambiente) -> None:
    """Lead ja atribuido antes da spec (INSERT sem gatilho): ninguem comeca o dia com "Nova"."""
    ana = await amb.vendedor("Ana")
    lead = await amb.lead("1", dono="vendedor", vendedor_id=ana)
    await amb.mensagem(lead, "cliente", _t(5))
    cliente = await amb.login_vendedor(ana, "ana@x.com")

    p = (await _cards_de(cliente, amb.loja))[str(lead)]["pendencia"]

    assert p["nova"] is False and p["nao_vistas"] == 0


async def test_aguardando_sem_vendedor_pede_a_todos(amb: Ambiente) -> None:
    ana = await amb.vendedor("Ana")
    lead = await amb.lead("1", dono="vendedor")
    cliente = await amb.login_vendedor(ana, "ana@x.com")
    gerente, _ = await amb.login_gerente()

    for quem in (cliente, gerente):
        p = (await _cards_de(quem, amb.loja))[str(lead)]["pendencia"]
        assert p["aguardando_sem_vendedor"] is True and p["nova"] is False


async def test_gerente_ve_nova_do_vendedor_ate_ele_abrir(amb: Ambiente) -> None:
    ana = await amb.vendedor("Ana")
    lead = await amb.lead("1")
    await amb.atribuir(lead, ana)
    ana_cliente = await amb.login_vendedor(ana, "ana@x.com")
    gerente, _ = await amb.login_gerente()

    async with gerente:
        p = _cards(await gerente.get(f"/lojas/{amb.loja}/leads"))[str(lead)]["pendencia"]
        assert p["nova_do_vendedor"] is True and p["nova"] is False
        resumo = (await gerente.get(f"/lojas/{amb.loja}/leads/pendencias")).json()
        assert resumo == {"total": 0, "leads": []}  # nao entra no numero do gerente

        async with ana_cliente:
            await ana_cliente.post(f"/lojas/{amb.loja}/leads/{lead}/visto")
        p = _cards(await gerente.get(f"/lojas/{amb.loja}/leads"))[str(lead)]["pendencia"]
        assert p["nova_do_vendedor"] is False


# --- visto: acesso -------------------------------------------------------------------------


async def test_visto_de_conversa_que_o_vendedor_nao_ve_e_404(amb: Ambiente) -> None:
    ana, bruno = await amb.vendedor("Ana"), await amb.vendedor("Bruno")
    do_bruno = await amb.lead("1", dono="vendedor", vendedor_id=bruno)
    cliente = await amb.login_vendedor(ana, "ana@x.com")
    async with cliente:
        r = await cliente.post(f"/lojas/{amb.loja}/leads/{do_bruno}/visto")
        inexistente = await cliente.post(
            f"/lojas/{amb.loja}/leads/00000000-0000-0000-0000-0000000000aa/visto"
        )

    assert r.status_code == 404 and inexistente.status_code == 404
    assert await amb.vistos() == []


# --- pendencias ----------------------------------------------------------------------------


async def test_pendencias_do_login_da_mais_recente_para_a_mais_antiga(amb: Ambiente) -> None:
    ana, bruno = await amb.vendedor("Ana"), await amb.vendedor("Bruno")
    nova = await amb.lead("1")
    aberta = await amb.lead("2")
    aguardando = await amb.lead("3", dono="vendedor")
    await amb.lead("4")  # da IA, sem vendedor
    do_bruno = await amb.lead("5")
    await amb.atribuir(nova, ana)
    await amb.atribuir(aberta, ana)
    await amb.atribuir(do_bruno, bruno)
    await amb.mensagem(nova, "cliente", _t(10))
    await amb.mensagem(aguardando, "cliente", _t(20))
    cliente = await amb.login_vendedor(ana, "ana@x.com")
    async with cliente:
        await cliente.post(f"/lojas/{amb.loja}/leads/{aberta}/visto")
        r = await cliente.get(f"/lojas/{amb.loja}/leads/pendencias")

    assert r.status_code == 200  # nao e engolida pela rota /leads/{lead_id}
    assert r.json() == {"total": 2, "leads": [str(aguardando), str(nova)]}


async def test_pendencias_do_admin_e_vazia(amb: Ambiente) -> None:
    await amb.lead("1", dono="vendedor")
    admin = await amb.login_admin()
    async with admin:
        r = await admin.get(f"/lojas/{amb.loja}/leads/pendencias")

    assert r.status_code == 200 and r.json() == {"total": 0, "leads": []}


# --- o gatilho nos caminhos que atribuem ----------------------------------------------------


async def test_assumir_pelo_painel_grava_a_atribuicao_e_nao_deixa_nova_para_quem_assumiu(
    amb: Ambiente,
) -> None:
    ana = await amb.vendedor("Ana")
    lead = await amb.lead("1")
    cliente = await amb.login_vendedor(ana, "ana@x.com")
    async with cliente:
        assert (
            await cliente.post(f"/lojas/{amb.loja}/leads/{lead}/assumir", json={})
        ).status_code == 200
        cards = _cards(await cliente.get(f"/lojas/{amb.loja}/leads"))

    async with amb.factory() as s:
        row = await s.get(Lead, lead)
        assert row is not None and row.vendedor_atribuido_em is not None
    # quem assume ja viu a conversa
    assert cards[str(lead)]["pendencia"]["nova"] is False


async def test_enviar_mensagem_marca_a_conversa_como_vista(amb: Ambiente) -> None:
    ana = await amb.vendedor("Ana")
    lead = await amb.lead("1", canal="instagram")  # sem adaptador: grava sem sair para a rede
    await amb.atribuir(lead, ana)
    cliente = await amb.login_vendedor(ana, "ana@x.com")
    async with cliente:
        r = await cliente.post(f"/lojas/{amb.loja}/leads/{lead}/mensagens", json={"texto": "oi"})
        assert r.status_code == 201
        cards = _cards(await cliente.get(f"/lojas/{amb.loja}/leads"))

    assert cards[str(lead)]["pendencia"]["nova"] is False


async def test_devolver_para_a_ia_nao_cria_nova(amb: Ambiente) -> None:
    ana = await amb.vendedor("Ana")
    lead = await amb.lead("1")
    await amb.atribuir(lead, ana)
    cliente = await amb.login_vendedor(ana, "ana@x.com")
    async with cliente:
        await cliente.post(f"/lojas/{amb.loja}/leads/{lead}/visto")
        assert (await cliente.post(f"/lojas/{amb.loja}/leads/{lead}/devolver")).status_code == 200
        cards = _cards(await cliente.get(f"/lojas/{amb.loja}/leads"))

    assert cards[str(lead)]["pendencia"]["nova"] is False
