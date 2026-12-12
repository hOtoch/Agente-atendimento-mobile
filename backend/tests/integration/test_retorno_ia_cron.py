"""Cron do retorno da IA de ponta a ponta com Postgres real (LLM e WhatsApp falsos, nada pago)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from arq.connections import ArqRedis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.db.atendimento import RepositorioAtendimentoSql
from app.adapters.outbound.db.models import Conversa, Evento, Lead, Loja, Mensagem
from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.application.agendamento import AgendadorEmMemoria, TravaEmMemoria
from app.application.canal import Canal, MensagemSaida
from app.application.handoff import ResumoHandoff
from app.application.relogio import RelogioFalso
from app.infra.ganchos import retorno_ia as ganchos_retorno_ia
from app.infra.settings import get_settings

pytestmark = pytest.mark.integration


class AvisoGravador:
    def __init__(self) -> None:
        self.chamadas: list[tuple[UUID, UUID, ResumoHandoff]] = []

    async def handoff_solicitado(self, loja_id: UUID, lead_id: UUID, resumo: ResumoHandoff) -> None:
        self.chamadas.append((loja_id, lead_id, resumo))


@pytest.fixture
async def factory(
    db_url: str, session: AsyncSession
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    # `session` garante o banco migrado
    engine = create_async_engine(db_url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


async def _cenario(
    factory: async_sessionmaker[AsyncSession],
    *,
    liberada: bool = True,
    espera_min: int = 6,
    cliente_escreve: bool = True,
) -> tuple[UUID, UUID, UUID]:
    agora = datetime.now(UTC)
    async with factory() as s:
        loja = Loja(nome="L", situacao_agente="liberado" if liberada else "aguardando_liberacao")
        s.add(loja)
        await s.flush()
        lead = Lead(loja_id=loja.id, telefone="5511", canal="whatsapp", dono="vendedor")
        s.add(lead)
        await s.flush()
        conversa = Conversa(loja_id=loja.id, lead_id=lead.id, canal="whatsapp")
        s.add(conversa)
        await s.flush()
        s.add(
            Evento(loja_id=loja.id, lead_id=lead.id, tipo="dono_mudou",
                   payload={"dono": "vendedor"}, criado_em=agora - timedelta(minutes=30))
        )  # fmt: skip
        if cliente_escreve:
            s.add(
                Mensagem(loja_id=loja.id, conversa_id=conversa.id, canal="whatsapp",
                         direcao="entrada", autor="cliente", conteudo="alguem?",
                         criado_em=agora - timedelta(minutes=espera_min))
            )  # fmt: skip
        await s.commit()
        return loja.id, lead.id, conversa.id


class CanalGravador:
    def __init__(self) -> None:
        self.enviadas: list[MensagemSaida] = []

    async def enviar(self, msg: MensagemSaida) -> None:
        self.enviadas.append(msg)


def _cron(
    factory: async_sessionmaker[AsyncSession],
    redis_pool: ArqRedis,
    aviso: AvisoGravador,
    canal: CanalGravador | None = None,
    llm: FakeLLM | None = None,
) -> tuple[Callable[[], Awaitable[int]], AgendadorEmMemoria]:
    relogio = RelogioFalso()
    agendador = AgendadorEmMemoria(relogio)
    cron = ganchos_retorno_ia.criar_cron(
        factory,
        get_settings(),
        redis=redis_pool,
        llm=llm or FakeLLM([RespostaRoteirizada(texto="Cliente esperando.")]),
        aviso_handoff=aviso,
        agendador=agendador,
        trava=TravaEmMemoria(relogio),
        canais={Canal.WHATSAPP: canal or CanalGravador()},
    )
    return cron, agendador


async def test_cron_devolve_a_conversa_a_ia_avisa_grava_o_evento_e_agenda(
    factory: async_sessionmaker[AsyncSession], redis_pool: ArqRedis
) -> None:
    loja_id, lead_id, conversa_id = await _cenario(factory)
    aviso = AvisoGravador()
    cron, agendador = _cron(factory, redis_pool, aviso)

    assert await cron() == 1

    async with factory() as s:
        lead = (await s.execute(select(Lead).where(Lead.id == lead_id))).scalar_one()
        assert lead.dono == "ia"
        eventos = list((await s.execute(select(Evento).where(Evento.lead_id == lead_id))).scalars())
        dono = [e for e in eventos if e.tipo == "dono_mudou"][-1]
        assert dono.payload == {"dono": "ia", "origem": "retorno_automatico"}
        (retorno,) = [e for e in eventos if e.tipo == "ia_retornou"]
        assert retorno.payload["minutos_espera"] in (6, 7)
        estado = await RepositorioAtendimentoSql(s).obter(loja_id, lead_id)
    assert estado.ia_retornou is True
    assert (
        estado.frase_retorno is not None
        and "enquanto isso eu sigo com você" in estado.frase_retorno
    )
    assert [(c[0], c[1]) for c in aviso.chamadas] == [(loja_id, lead_id)]
    assert aviso.chamadas[0][2].conversa_com_ia is True
    assert await agendador.pendente(conversa_id) is not None

    # a conversa ja e da IA: o proximo minuto nao faz nada
    assert await cron() == 0
    assert len(aviso.chamadas) == 1


async def test_cron_nao_faz_nada_com_loja_nao_liberada(
    factory: async_sessionmaker[AsyncSession], redis_pool: ArqRedis
) -> None:
    _, lead_id, conversa_id = await _cenario(factory, liberada=False)
    aviso = AvisoGravador()
    cron, agendador = _cron(factory, redis_pool, aviso)

    await cron()

    async with factory() as s:
        lead = (await s.execute(select(Lead).where(Lead.id == lead_id))).scalar_one()
        assert lead.dono == "vendedor"
    assert aviso.chamadas == []
    assert await agendador.pendente(conversa_id) is None


async def test_cron_ignora_quem_esta_dentro_do_prazo(
    factory: async_sessionmaker[AsyncSession], redis_pool: ArqRedis
) -> None:
    await _cenario(factory, espera_min=1)
    aviso = AvisoGravador()
    cron, _ = _cron(factory, redis_pool, aviso)
    assert await cron() == 0
    assert aviso.chamadas == []


async def test_cron_cliente_calado_envia_frase_e_retomada_e_nao_agenda(
    factory: async_sessionmaker[AsyncSession], redis_pool: ArqRedis
) -> None:
    """Opcao B (padrao ligado): o cliente nao escreveu depois da transferencia (ha 30 min)."""
    loja_id, lead_id, conversa_id = await _cenario(factory, cliente_escreve=False)
    aviso = AvisoGravador()
    canal = CanalGravador()
    llm = FakeLLM(  # 1a chamada: o resumo do handoff; 2a: a retomada
        [
            RespostaRoteirizada(texto="Cliente esperando."),
            RespostaRoteirizada(texto="Posso te ajudar a escolher o aparelho?"),
        ]
    )
    cron, agendador = _cron(factory, redis_pool, aviso, canal, llm)

    assert await cron() == 1

    async with factory() as s:
        lead = (await s.execute(select(Lead).where(Lead.id == lead_id))).scalar_one()
        assert lead.dono == "ia"
        eventos = list((await s.execute(select(Evento).where(Evento.lead_id == lead_id))).scalars())
        (retorno,) = [e for e in eventos if e.tipo == "ia_retornou"]
        assert retorno.payload["motivo"] == "calado"
        saidas = list(
            (
                await s.execute(
                    select(Mensagem).where(
                        Mensagem.conversa_id == conversa_id, Mensagem.direcao == "saida"
                    )
                )
            ).scalars()
        )
    (enviada,) = canal.enviadas
    assert (enviada.texto or "").endswith("Posso te ajudar a escolher o aparelho?")
    assert [(m.autor, m.conteudo) for m in saidas] == [("ia", enviada.texto)]
    assert [(c[0], c[1]) for c in aviso.chamadas] == [(loja_id, lead_id)]
    assert await agendador.pendente(conversa_id) is None

    # uma vez so: a conversa ja e da IA
    assert await cron() == 0
    assert len(canal.enviadas) == 1
