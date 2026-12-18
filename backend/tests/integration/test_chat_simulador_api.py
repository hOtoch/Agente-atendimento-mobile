"""Chat web do Simulador (autenticado) com o app real e Postgres isolado; barramento em memoria."""

import asyncio
import json
from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.barramento.memoria import BarramentoEmMemoria
from app.adapters.outbound.canal.webchat import WebChatAdapter, topico_webchat
from app.adapters.outbound.db.models import Lead, Mensagem
from app.application.auth.memoria import MemoriaSessoes
from app.application.canal import Canal, MensagemSaida, TipoMensagem
from app.application.onboarding import SessoesSimuladorEmMemoria
from app.infra.dependencias import (
    get_agendar,
    get_barramento,
    get_session,
    get_sessoes,
    get_sessoes_simulador,
)
from app.main import app
from tests.integration.conftest import aplicar_migrations
from tests.integration.lojas import criar_loja_no_banco

pytestmark = pytest.mark.integration


class Ambiente:
    def __init__(
        self,
        client: httpx.AsyncClient,
        barramento: BarramentoEmMemoria,
        factory: async_sessionmaker[AsyncSession],
    ) -> None:
        self.client = client
        self.barramento = barramento
        self.factory = factory
        self.agendadas: list[UUID] = []
        self.simulador = SessoesSimuladorEmMemoria()
        self.sessoes = MemoriaSessoes()


@pytest.fixture
async def amb(db_url: str) -> AsyncIterator[Ambiente]:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    barramento = BarramentoEmMemoria()

    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            try:
                yield s
            except BaseException:
                await s.rollback()
                raise

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        a = Ambiente(c, barramento, factory)

        async def agendar(conversa_id: UUID) -> None:
            a.agendadas.append(conversa_id)

        app.dependency_overrides[get_session] = _sessao
        app.dependency_overrides[get_barramento] = lambda: barramento
        app.dependency_overrides[get_agendar] = lambda: agendar
        app.dependency_overrides[get_sessoes_simulador] = lambda: a.simulador
        app.dependency_overrides[get_sessoes] = lambda: a.sessoes
        yield a
    app.dependency_overrides.clear()
    await engine.dispose()


async def _loja(c: httpx.AsyncClient) -> str:
    return await criar_loja_no_banco("Loja Web")


async def _sessao_web(c: httpx.AsyncClient, loja: str) -> str:
    r = await c.post(f"/lojas/{loja}/simulador/sessoes")
    assert r.status_code == 201
    return str(r.json()["sessao"])


def _corpo(id_cliente: str = "c1", texto: str = "oi") -> dict[str, object]:
    return {"id_cliente": id_cliente, "tipo": "texto", "texto": texto}


async def test_cria_sessao_uuid(amb: Ambiente) -> None:
    loja = await _loja(amb.client)
    UUID(await _sessao_web(amb.client, loja))


@pytest.mark.autenticacao_real
async def test_sem_login_401(amb: Ambiente) -> None:
    loja = await _loja(amb.client)
    sessao = uuid4().hex
    amb.simulador.sessoes.add((UUID(loja), sessao))
    base = f"/lojas/{loja}/simulador"
    r = await amb.client.post(f"{base}/sessoes/{sessao}/mensagens", json=_corpo())
    assert r.status_code == 401
    r = await amb.client.post(f"{base}/midias", files={"arquivo": ("a.png", b"x", "image/png")})
    assert r.status_code == 401
    assert (await amb.client.get(f"{base}/sessoes/{sessao}/stream")).status_code == 401
    assert amb.agendadas == []


@pytest.mark.autenticacao_real
async def test_login_de_outra_loja_403(amb: Ambiente) -> None:
    loja = await _loja(amb.client)
    amb.client.cookies.set("sessao", await amb.sessoes.criar(uuid4(), uuid4()))
    sessao = uuid4().hex
    r = await amb.client.post(f"/lojas/{loja}/simulador/sessoes/{sessao}/mensagens", json=_corpo())
    assert r.status_code == 403
    assert amb.agendadas == []


@pytest.mark.autenticacao_real
async def test_login_valido_envia_mensagem_202(amb: Ambiente) -> None:
    loja = await _loja(amb.client)
    amb.client.cookies.set("sessao", await amb.sessoes.criar(uuid4(), UUID(loja)))
    sessao = await _sessao_web(amb.client, loja)
    r = await amb.client.post(f"/lojas/{loja}/simulador/sessoes/{sessao}/mensagens", json=_corpo())
    assert r.status_code == 202


async def test_sessao_nao_registrada_404_sem_enfileirar(amb: Ambiente) -> None:
    loja = await _loja(amb.client)
    url = f"/lojas/{loja}/simulador/sessoes/{uuid4().hex}"
    r = await amb.client.post(f"{url}/mensagens", json=_corpo())
    assert r.status_code == 404
    assert (await amb.client.get(f"{url}/stream")).status_code == 404
    assert amb.agendadas == []
    async with amb.factory() as s:
        total = (await s.execute(select(func.count()).select_from(Mensagem))).scalar_one()
    assert total == 0


async def test_sessao_de_outra_loja_404(amb: Ambiente) -> None:
    loja = await _loja(amb.client)
    sessao = uuid4().hex
    amb.simulador.sessoes.add((uuid4(), sessao))
    r = await amb.client.post(f"/lojas/{loja}/simulador/sessoes/{sessao}/mensagens", json=_corpo())
    assert r.status_code == 404
    assert amb.agendadas == []


@pytest.mark.parametrize(
    ("metodo", "caminho"),
    [
        ("GET", "/webchat/{loja}"),
        ("POST", "/webchat/{loja}/sessoes"),
        ("POST", "/webchat/{loja}/midias"),
        ("POST", "/webchat/{loja}/sessoes/abc/mensagens"),
        ("GET", "/webchat/{loja}/sessoes/abc/stream"),
    ],
)
async def test_rotas_publicas_removidas(amb: Ambiente, metodo: str, caminho: str) -> None:
    loja = await _loja(amb.client)
    r = await amb.client.request(metodo, caminho.format(loja=loja), json=_corpo())
    assert r.status_code == 404


async def test_post_persiste_agenda_e_responde_202(amb: Ambiente) -> None:
    loja = await _loja(amb.client)
    sessao = await _sessao_web(amb.client, loja)
    r = await amb.client.post(f"/lojas/{loja}/simulador/sessoes/{sessao}/mensagens", json=_corpo())
    assert r.status_code == 202
    corpo = r.json()
    assert corpo["nova"] is True
    assert amb.agendadas == [UUID(corpo["conversa_id"])]
    async with amb.factory() as s:
        total = (await s.execute(select(func.count()).select_from(Mensagem))).scalar_one()
    assert total == 1


async def test_mesmo_id_cliente_nao_duplica_e_reagenda_se_pendente(amb: Ambiente) -> None:
    loja = await _loja(amb.client)
    sessao = await _sessao_web(amb.client, loja)
    url = f"/lojas/{loja}/simulador/sessoes/{sessao}/mensagens"
    r1 = await amb.client.post(url, json=_corpo())
    r2 = await amb.client.post(url, json=_corpo())
    assert r2.status_code == 202
    assert r2.json() == {"conversa_id": r1.json()["conversa_id"], "nova": False}
    # Spec 031: a repetida ainda nao atendida e agendada de novo (o cursor impede resposta dupla).
    assert len(amb.agendadas) == 2


async def test_texto_obrigatorio_para_tipo_texto(amb: Ambiente) -> None:
    loja = await _loja(amb.client)
    sessao = await _sessao_web(amb.client, loja)
    r = await amb.client.post(
        f"/lojas/{loja}/simulador/sessoes/{sessao}/mensagens",
        json={"id_cliente": "c1", "tipo": "texto"},
    )
    assert r.status_code == 422


async def test_sse_entrega_mensagem_publicada(amb: Ambiente) -> None:
    loja = await _loja(amb.client)
    sessao = await _sessao_web(amb.client, loja)
    topico = topico_webchat(UUID(loja), sessao)

    async def ler() -> list[str]:
        linhas: list[str] = []
        async with amb.client.stream(
            "GET", f"/lojas/{loja}/simulador/sessoes/{sessao}/stream"
        ) as r:
            assert r.status_code == 200
            assert r.headers["content-type"].startswith("text/event-stream")
            async for linha in r.aiter_lines():
                linhas.append(linha)
        return linhas

    # ASGITransport so entrega o corpo quando a resposta termina: o teste publica e
    # depois fecha o topico (BarramentoEmMemoria.fechar), o que encerra o stream.
    tarefa = asyncio.create_task(ler())
    await asyncio.sleep(0.3)
    await WebChatAdapter(amb.barramento).enviar(
        MensagemSaida(
            loja_id=UUID(loja),
            canal=Canal.WEBCHAT,
            destinatario=sessao,
            tipo=TipoMensagem.TEXTO,
            texto="resposta",
            midia_url=None,
        )
    )
    amb.barramento.fechar(topico)
    linhas = await asyncio.wait_for(tarefa, 5)
    dados = [json.loads(linha[5:]) for linha in linhas if linha.startswith("data:")]
    assert dados[0]["texto"] == "resposta"


async def test_sse_nao_segura_conexao_do_banco_enquanto_o_stream_esta_aberto(
    amb: Ambiente,
) -> None:
    """Cada aba aberta segurava uma conexao do pool ate o stream acabar: com ~12 abas o pool
    (5 + 10) esgotava e toda rota com banco dava 500 (incidente de 2026-12-02)."""
    loja = await _loja(amb.client)
    sessao = await _sessao_web(amb.client, loja)
    topico = topico_webchat(UUID(loja), sessao)
    pool = amb.factory.kw["bind"].pool

    async def ler() -> int:
        async with amb.client.stream(
            "GET", f"/lojas/{loja}/simulador/sessoes/{sessao}/stream"
        ) as r:
            assert r.status_code == 200
            return len([linha async for linha in r.aiter_lines()])

    tarefa = asyncio.create_task(ler())
    await asyncio.sleep(0.3)
    emprestadas = pool.checkedout()
    amb.barramento.fechar(topico)
    await asyncio.wait_for(tarefa, 5)
    assert emprestadas == 0


async def test_primeira_mensagem_cria_lead_mas_ele_fica_fora_do_kanban(amb: Ambiente) -> None:
    """Spec 057: o lead do Simulador existe (a barra de depuracao o abre), mas nao e cliente."""
    loja = await _loja(amb.client)
    sessao = await _sessao_web(amb.client, loja)

    r = await amb.client.post(f"/lojas/{loja}/simulador/sessoes/{sessao}/mensagens", json=_corpo())
    assert r.status_code == 202

    etapas = (await amb.client.get(f"/lojas/{loja}/leads")).json()["etapas"]
    assert all(e["leads"] == [] for e in etapas)
    async with amb.factory() as s:
        lead = (await s.execute(select(Lead).where(Lead.loja_id == UUID(loja)))).scalar_one()
    assert (lead.canal, lead.etapa, lead.telefone) == ("webchat", "novo_contato", sessao)
