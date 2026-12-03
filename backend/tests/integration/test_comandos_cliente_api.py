"""`/reset` e `/ia` do cliente pelas rotas reais (Evolution e webchat), com Postgres isolado.

Canal de saida e barramento falsos; o preprocessador e o resto da cadeia sao os de producao.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import replace
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.barramento.memoria import BarramentoEmMemoria
from app.adapters.outbound.canal.enviadas import RegistroEnviadasMemoria
from app.adapters.outbound.db.config import RepositorioConfigLojaSql
from app.adapters.outbound.db.models import Evento, Lead, Loja, Mensagem
from app.application.canal import MensagemSaida
from app.application.config.modelos import PerfilLoja
from app.application.onboarding import SessoesSimuladorEmMemoria
from app.application.whatsapp import nome_instancia
from app.domain.onboarding import SituacaoAgente
from app.infra import dependencias
from app.infra.dependencias import (
    get_agendar,
    get_barramento,
    get_registro_enviadas,
    get_session,
    get_sessoes_simulador,
    get_whatsapp_gateway,
)
from app.infra.ganchos import comandos as ganchos_comandos
from app.infra.settings import Settings, get_settings
from app.main import app
from tests.integration.conftest import aplicar_migrations
from tests.integration.lojas import criar_loja_no_banco

pytestmark = pytest.mark.integration

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "evolution"
TOKEN = "segredo-de-teste"


class CanalFalso:
    def __init__(self) -> None:
        self.enviadas: list[MensagemSaida] = []

    async def enviar(self, msg: MensagemSaida) -> None:
        self.enviadas.append(msg)


class GatewayInerte:
    """So existe para o `get_processar_whatsapp` montar; o comando usa o canal falso."""


class Ambiente:
    def __init__(
        self,
        client: httpx.AsyncClient,
        factory: async_sessionmaker[AsyncSession],
        canal: CanalFalso,
    ) -> None:
        self.client = client
        self.factory = factory
        self.canal = canal
        self.agendadas: list[UUID] = []
        self.simulador = SessoesSimuladorEmMemoria()
        self.n = 0

    async def loja(self, situacao: SituacaoAgente = SituacaoAgente.LIBERADO) -> UUID:
        """Loja nova nasce `aguardando_onboarding`: aqui vale liberada, salvo pedido."""
        loja = UUID(await criar_loja_no_banco("Loja Comandos"))
        async with self.factory() as s:
            await s.execute(update(Loja).where(Loja.id == loja).values(situacao_agente=situacao))
            await s.commit()
        return loja

    async def contar(self, modelo: type) -> int:
        async with self.factory() as s:
            return (await s.execute(select(func.count()).select_from(modelo))).scalar_one()

    async def desligar_comandos(self, loja: UUID) -> None:
        async with self.factory() as s:
            perfil = PerfilLoja(
                nome_exibicao="Loja", tom_de_voz="x", endereco="Rua", horarios={},
                whatsapp_contato="5511900000000",
            )  # fmt: skip
            await RepositorioConfigLojaSql(s).salvar_perfil(
                loja, replace(perfil, comandos_cliente_ativos=False)
            )
            await s.commit()

    async def dono_do_lead(self, dono: str) -> None:
        async with self.factory() as s:
            await s.execute(update(Lead).values(dono=dono))
            await s.commit()

    async def zap(self, loja: UUID, texto: str, id_whatsapp: str) -> dict[str, Any]:
        dados: dict[str, Any] = json.loads(
            (FIXTURES / "texto_conversation.json").read_text("utf-8")
        )
        dados["instance"] = nome_instancia(loja)
        dados["data"]["key"]["id"] = id_whatsapp
        dados["data"]["message"]["conversation"] = texto
        r = await self.client.post(
            "/webhooks/evolution", json=dados, headers={"X-Webhook-Token": TOKEN}
        )
        assert r.status_code == 200
        return dict(r.json())

    async def web(self, loja: UUID, texto: str, id_cliente: str) -> dict[str, Any]:
        await self.simulador.registrar(loja, "sessao1")
        r = await self.client.post(
            f"/lojas/{loja}/simulador/sessoes/sessao1/mensagens",
            json={"id_cliente": id_cliente, "tipo": "texto", "texto": texto},
        )
        assert r.status_code == 202
        return dict(r.json())


@pytest.fixture
async def amb(db_url: str, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Ambiente]:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    canal, barramento, registro = CanalFalso(), BarramentoEmMemoria(), RegistroEnviadasMemoria()
    settings = Settings(
        _env_file=None,
        evolution_webhook_token=TOKEN,
        whatsapp_eco_graca_s=0,
        api_publica_url="http://api.test",
    )

    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            try:
                yield s
            except BaseException:
                await s.rollback()
                raise

    def ganchos(_factory: Any, cfg: Settings | None = None) -> Any:
        pre = ganchos_comandos.criar(factory, settings, barramento=barramento, canal_whatsapp=canal)
        return (pre,), ()

    monkeypatch.setattr(dependencias, "criar_ganchos_entrada", ganchos)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        a = Ambiente(c, factory, canal)
        simulador = a.simulador

        async def agendar(conversa_id: UUID) -> None:
            a.agendadas.append(conversa_id)

        app.dependency_overrides[get_session] = _sessao
        app.dependency_overrides[get_barramento] = lambda: barramento
        app.dependency_overrides[get_agendar] = lambda: agendar
        app.dependency_overrides[get_sessoes_simulador] = lambda: simulador
        app.dependency_overrides[get_whatsapp_gateway] = lambda: GatewayInerte()
        app.dependency_overrides[get_registro_enviadas] = lambda: registro
        app.dependency_overrides[get_settings] = lambda: settings
        yield a
    app.dependency_overrides.clear()
    await engine.dispose()


async def test_evolution_reset_apaga_o_lead_responde_e_a_proxima_cria_outro(amb: Ambiente) -> None:
    loja = await amb.loja()
    await amb.zap(loja, "oi, tem iPhone?", "A1")
    async with amb.factory() as s:
        primeiro = (await s.execute(select(Lead.id))).scalar_one()
    assert len(amb.agendadas) == 1

    r = await amb.zap(loja, "/reset", "A2")
    assert r == {"resultado": "duplicada"}  # nao foi registrada: a IA nao ve o comando
    assert await amb.contar(Lead) == 0
    assert await amb.contar(Mensagem) == 0
    assert len(amb.agendadas) == 1  # nada novo agendado
    [resposta] = amb.canal.enviadas
    assert (resposta.texto, resposta.destinatario) == (
        "Conversa reiniciada. Como posso te ajudar?",
        "5511987654321",
    )
    # o evento sobrevive ao lead, desvinculado
    async with amb.factory() as s:
        evento = (
            await s.execute(select(Evento).where(Evento.tipo == "comando_cliente"))
        ).scalar_one()
    assert evento.lead_id is None
    assert evento.payload == {"comando": "reset", "canal": "whatsapp"}

    await amb.zap(loja, "oi de novo", "A3")
    async with amb.factory() as s:
        novo = (await s.execute(select(Lead.id))).scalar_one()
    assert novo != primeiro


async def test_evolution_ia_devolve_da_conversa_do_vendedor(amb: Ambiente) -> None:
    loja = await amb.loja()
    await amb.zap(loja, "oi", "B1")
    await amb.dono_do_lead("vendedor")
    await amb.zap(loja, "/IA", "B2")
    async with amb.factory() as s:
        lead = (await s.execute(select(Lead))).scalar_one()
    assert lead.dono == "ia"
    assert await amb.contar(Mensagem) == 1  # so o "oi"
    assert "voltei a te atender" in (amb.canal.enviadas[0].texto or "")


async def test_evolution_frase_que_cita_o_comando_nao_e_comando(amb: Ambiente) -> None:
    loja = await amb.loja()
    r = await amb.zap(loja, "me explica o /reset", "C1")
    assert r == {"resultado": "processada"}
    assert await amb.contar(Lead) == 1
    assert amb.canal.enviadas == []
    assert len(amb.agendadas) == 1


async def test_evolution_opcao_desligada_o_texto_vira_mensagem_comum(amb: Ambiente) -> None:
    loja = await amb.loja()
    await amb.desligar_comandos(loja)
    r = await amb.zap(loja, "/reset", "D1")
    assert r == {"resultado": "processada"}
    async with amb.factory() as s:
        msg = (await s.execute(select(Mensagem))).scalar_one()
    assert msg.conteudo == "/reset"
    assert amb.canal.enviadas == []
    assert len(amb.agendadas) == 1


async def test_webchat_reset_e_ia_tem_o_mesmo_comportamento(amb: Ambiente) -> None:
    loja = await amb.loja()
    await amb.web(loja, "oi", "w1")
    await amb.dono_do_lead("vendedor")

    await amb.web(loja, "/ia", "w2")
    async with amb.factory() as s:
        assert (await s.execute(select(Lead.dono))).scalar_one() == "ia"
    assert amb.canal.enviadas == []  # webchat responde pelo barramento, nao pelo canal do zap

    r = await amb.web(loja, " /Reset ", "w3")
    assert r["nova"] is False
    assert await amb.contar(Lead) == 0
    assert await amb.contar(Mensagem) == 0
    assert len(amb.agendadas) == 1


async def test_webchat_responde_pelo_barramento(amb: Ambiente) -> None:
    from app.adapters.outbound.canal.webchat import topico_webchat

    loja = await amb.loja()
    barramento = app.dependency_overrides[get_barramento]()
    fluxo = barramento.assinar(topico_webchat(loja, "sessao1"))
    await amb.web(loja, "/reset", "w1")
    recebido = await fluxo.__anext__()
    assert recebido["texto"] == "Conversa reiniciada. Como posso te ajudar?"
    barramento.fechar(topico_webchat(loja, "sessao1"))
    await fluxo.aclose()


async def test_loja_nao_liberada_o_comando_vira_mensagem_comum(amb: Ambiente) -> None:
    loja = await amb.loja(SituacaoAgente.AGUARDANDO_LIBERACAO)
    r = await amb.web(loja, "/reset", "w1")
    assert r["nova"] is True
    assert await amb.contar(Lead) == 1  # nao reiniciou nada: o texto foi gravado como mensagem
    assert await amb.contar(Mensagem) == 1
    assert amb.canal.enviadas == []
