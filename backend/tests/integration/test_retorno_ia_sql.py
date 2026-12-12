"""Leitura do retorno da IA com Postgres real: candidatas e situacao da espera."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.followup import RepositorioConfigFollowupSql
from app.adapters.outbound.db.models import Conversa, Evento, Lead, Loja, Mensagem
from app.adapters.outbound.db.retorno_ia import LeituraRetornoSql
from app.domain.followup import ConfigFollowup

pytestmark = pytest.mark.integration

AGORA = datetime(2026, 12, 3, 15, 0, tzinfo=UTC)
T0 = AGORA - timedelta(minutes=30)  # o lead foi para o vendedor


def _minutos(n: int) -> datetime:
    return AGORA - timedelta(minutes=n)


class Cenario:
    def __init__(self, session: AsyncSession, loja_id: UUID, lead_id: UUID, conversa_id: UUID):
        self.session = session
        self.loja_id = loja_id
        self.lead_id = lead_id
        self.conversa_id = conversa_id

    async def evento(self, em: datetime, dono: str) -> None:
        self.session.add(
            Evento(loja_id=self.loja_id, lead_id=self.lead_id, tipo="dono_mudou",
                   payload={"dono": dono}, criado_em=em)
        )  # fmt: skip
        await self.session.flush()

    async def mensagem(self, em: datetime, autor: str) -> None:
        self.session.add(
            Mensagem(loja_id=self.loja_id, conversa_id=self.conversa_id, canal="whatsapp",
                     direcao="entrada" if autor == "cliente" else "saida", autor=autor,
                     conteudo="x", criado_em=em)
        )  # fmt: skip
        await self.session.flush()


async def _cenario(
    session: AsyncSession, *, dono: str = "vendedor", transferido_em: datetime | None = T0
) -> Cenario:
    loja = Loja(nome="L")
    session.add(loja)
    await session.flush()
    lead = Lead(loja_id=loja.id, telefone="5511", canal="whatsapp", dono=dono)
    session.add(lead)
    await session.flush()
    conversa = Conversa(loja_id=loja.id, lead_id=lead.id, canal="whatsapp")
    session.add(conversa)
    await session.flush()
    c = Cenario(session, loja.id, lead.id, conversa.id)
    if transferido_em is not None:
        await c.evento(transferido_em, "vendedor")
    return c


async def _prazo(session: AsyncSession, loja_id: UUID, minutos: int | None) -> None:
    await RepositorioConfigFollowupSql(session).salvar(
        loja_id, ConfigFollowup(retorno_ia_minutos=minutos)
    )


async def _opcoes(
    session: AsyncSession,
    loja_id: UUID,
    *,
    a: bool = True,
    b: bool = True,
    calado_min: int = 15,
    prazo: int | None = 5,
) -> None:
    await RepositorioConfigFollowupSql(session).salvar(
        loja_id,
        ConfigFollowup(
            retorno_ia_minutos=prazo,
            retorno_apos_fala_vendedor=a,
            retorno_cliente_calado=b,
            retorno_calado_minutos=calado_min,
        ),
    )


async def _candidatas(session: AsyncSession) -> list[tuple[UUID, UUID]]:
    return await LeituraRetornoSql(session).candidatas(AGORA)


async def test_candidata_apos_prazo(session: AsyncSession) -> None:
    c = await _cenario(session)
    await c.mensagem(_minutos(5), "cliente")

    assert await _candidatas(session) == [(c.loja_id, c.conversa_id)]
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None
    assert s.dono_vendedor is True
    assert s.ultima_fala_vendedor_em is None
    assert s.primeira_espera_em == _minutos(5)
    assert s.prazo_min == 5  # loja sem linha em config_followup: padrao do dominio


async def test_antes_do_prazo_nao_e_candidata(session: AsyncSession) -> None:
    c = await _cenario(session)
    await c.mensagem(_minutos(4), "cliente")
    assert await _candidatas(session) == []
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None and s.primeira_espera_em == _minutos(4)


async def test_conta_da_primeira_mensagem_sem_resposta(session: AsyncSession) -> None:
    c = await _cenario(session)
    await c.mensagem(_minutos(9), "cliente")
    await c.mensagem(_minutos(2), "cliente")
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None and s.primeira_espera_em == _minutos(9)
    assert await _candidatas(session) == [(c.loja_id, c.conversa_id)]


async def test_a_fala_da_ia_ou_o_aviso_do_vigia_nao_zera_a_espera(session: AsyncSession) -> None:
    c = await _cenario(session)
    await c.mensagem(_minutos(6), "cliente")
    await c.mensagem(_minutos(5), "ia")  # "um vendedor ja vai te responder"
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None and s.primeira_espera_em == _minutos(6)
    assert await _candidatas(session) == [(c.loja_id, c.conversa_id)]


async def test_vendedor_falou_depois_da_transferencia_nao_e_candidata(
    session: AsyncSession,
) -> None:
    c = await _cenario(session)
    await c.mensagem(_minutos(9), "cliente")
    await c.mensagem(_minutos(8), "vendedor")
    assert await _candidatas(session) == []
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None and s.ultima_fala_vendedor_em is not None


async def test_fala_do_vendedor_antes_da_transferencia_nao_conta(session: AsyncSession) -> None:
    c = await _cenario(session, transferido_em=None)
    await c.mensagem(T0 - timedelta(hours=1), "vendedor")  # atendimento anterior
    await c.evento(T0 - timedelta(minutes=50), "ia")  # devolvido a IA
    await c.evento(T0, "vendedor")  # transferido de novo
    await c.mensagem(_minutos(6), "cliente")
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None and s.ultima_fala_vendedor_em is None
    assert await _candidatas(session) == [(c.loja_id, c.conversa_id)]


async def test_assumiu_sem_falar_e_candidata(session: AsyncSession) -> None:
    c = await _cenario(session)
    await c.mensagem(_minutos(10), "cliente")
    await c.evento(_minutos(7), "vendedor:00000000-0000-0000-0000-000000000001")  # "Assumir"

    assert await _candidatas(session) == [(c.loja_id, c.conversa_id)]
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None and s.primeira_espera_em == _minutos(10)


async def test_mensagem_anterior_a_transferencia_nao_e_espera(session: AsyncSession) -> None:
    c = await _cenario(session)
    await _opcoes(session, c.loja_id, b=False)  # com a B ligada, o silencio seria CALADO
    await c.mensagem(T0 - timedelta(minutes=1), "cliente")  # a que levou a IA a transferir
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None and s.primeira_espera_em is None
    assert await _candidatas(session) == []


async def test_depois_de_uma_devolucao_conta_so_da_nova_transferencia(
    session: AsyncSession,
) -> None:
    c = await _cenario(session)
    await c.mensagem(_minutos(25), "cliente")
    await c.evento(_minutos(20), "ia")  # devolvida
    await c.evento(_minutos(3), "vendedor")  # transferida de novo
    await c.mensagem(_minutos(2), "cliente")
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None and s.primeira_espera_em == _minutos(2)
    assert await _candidatas(session) == []


async def test_dono_ia_nao_e_candidata(session: AsyncSession) -> None:
    c = await _cenario(session, dono="ia")
    await c.mensagem(_minutos(20), "cliente")
    assert await _candidatas(session) == []
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None and s.dono_vendedor is False


async def test_prazo_nulo_nunca_e_candidata(session: AsyncSession) -> None:
    c = await _cenario(session)
    await _prazo(session, c.loja_id, None)
    await c.mensagem(_minutos(600), "cliente")
    assert await _candidatas(session) == []
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None and s.prazo_min is None


async def test_prazo_por_loja(session: AsyncSession) -> None:
    curta = await _cenario(session)
    longa = await _cenario(session)
    await _prazo(session, curta.loja_id, 2)
    await _prazo(session, longa.loja_id, 30)
    for c in (curta, longa):
        await c.mensagem(_minutos(3), "cliente")

    assert await _candidatas(session) == [(curta.loja_id, curta.conversa_id)]
    s = await LeituraRetornoSql(session).situacao(longa.conversa_id, AGORA)
    assert s is not None and s.prazo_min == 30


async def test_conversa_inexistente_devolve_none(session: AsyncSession) -> None:
    assert await LeituraRetornoSql(session).situacao(uuid4(), AGORA) is None


async def test_fala_do_vendedor_que_pausou_pelo_celular_conta(session: AsyncSession) -> None:
    """Revisao do PR #225 (rodada 1): pelo celular da loja (fromMe), a mensagem do vendedor e
    gravada ANTES do `dono_mudou` da pausa; ela conta como fala e a IA nao toma a conversa."""
    c = await _cenario(session, dono="vendedor", transferido_em=None)
    await _opcoes(session, c.loja_id, a=False)
    await c.mensagem(T0 - timedelta(seconds=1), "vendedor")  # "Oi, aqui e o Joao da loja"
    await c.evento(T0, "vendedor")  # pausa pelo celular (origem celular_da_loja)
    await c.mensagem(_minutos(20), "cliente")  # "pode"
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None and s.ultima_fala_vendedor_em is not None
    assert await _candidatas(session) == []


async def test_espera_antiga_nao_e_candidata(session: AsyncSession) -> None:
    """Revisao do PR #225 (rodada 1): no 1o minuto depois do deploy o cron nao pode devolver a
    IA conversas paradas ha dias; so entra espera de ate 12 h."""
    c = await _cenario(session, transferido_em=AGORA - timedelta(days=30))
    await c.mensagem(AGORA - timedelta(days=29), "cliente")
    assert await _candidatas(session) == []


async def test_espera_de_3h_e_candidata(session: AsyncSession) -> None:
    """Sistema parado por 3 h: a espera ainda e respondida (ate 12 h)."""
    c = await _cenario(session, transferido_em=AGORA - timedelta(hours=5))
    await c.mensagem(AGORA - timedelta(hours=3), "cliente")
    assert await _candidatas(session) == [(c.loja_id, c.conversa_id)]


async def test_espera_de_13h_nao_e_candidata(session: AsyncSession) -> None:
    c = await _cenario(session, transferido_em=AGORA - timedelta(hours=14))
    await c.mensagem(AGORA - timedelta(hours=13), "cliente")
    assert await _candidatas(session) == []
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None and s.primeira_espera_em is None


async def test_mensagem_nova_depois_de_espera_antiga_abre_espera_nova(
    session: AsyncSession,
) -> None:
    """Revisao do PR #225 (rodada 2): com o teto preso a 1a mensagem, a conversa ficava fora para
    sempre. A mensagem recente do cliente abre uma espera nova e so ela conta (as antigas nao sao
    respondidas)."""
    c = await _cenario(session, transferido_em=AGORA - timedelta(days=3))
    await c.mensagem(AGORA - timedelta(days=3) + timedelta(minutes=1), "cliente")
    await c.mensagem(_minutos(10), "cliente")  # "ainda tem o iPhone?"
    assert await _candidatas(session) == [(c.loja_id, c.conversa_id)]
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None and s.primeira_espera_em == _minutos(10)


async def test_mensagem_nova_depois_de_espera_de_13h_abre_espera_nova(
    session: AsyncSession,
) -> None:
    c = await _cenario(session, transferido_em=AGORA - timedelta(hours=15))
    await c.mensagem(AGORA - timedelta(hours=13), "cliente")
    await c.mensagem(_minutos(10), "cliente")
    assert await _candidatas(session) == [(c.loja_id, c.conversa_id)]
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None and s.primeira_espera_em == _minutos(10)


# --- opcoes da loja (M42): A (apos fala do vendedor), B (cliente calado) -----------------------


async def test_opcao_a_vendedor_falou_e_cliente_escreveu(session: AsyncSession) -> None:
    c = await _cenario(session)
    await _opcoes(session, c.loja_id, a=True)
    await c.mensagem(_minutos(25), "cliente")
    await c.mensagem(_minutos(20), "vendedor")  # "ja te respondo"
    await c.mensagem(_minutos(8), "cliente")  # sem resposta depois
    await c.mensagem(_minutos(3), "cliente")

    assert await _candidatas(session) == [(c.loja_id, c.conversa_id)]
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None
    assert s.apos_fala_vendedor is True
    assert s.ultima_fala_vendedor_em == _minutos(20)
    assert s.primeira_espera_em == _minutos(8)  # conta da 1a mensagem depois da fala
    assert s.transferido_em == T0
    assert s.cliente_escreveu_desde_transferencia is True


async def test_opcao_a_desligada_vendedor_falou_nao_e_candidata(session: AsyncSession) -> None:
    c = await _cenario(session)
    await _opcoes(session, c.loja_id, a=False)
    await c.mensagem(_minutos(20), "vendedor")
    await c.mensagem(_minutos(8), "cliente")
    assert await _candidatas(session) == []
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None and s.apos_fala_vendedor is False


async def test_opcao_a_cliente_escreveu_antes_da_fala_nao_e_espera(session: AsyncSession) -> None:
    c = await _cenario(session)
    await _opcoes(session, c.loja_id, a=True)
    await c.mensagem(_minutos(20), "cliente")
    await c.mensagem(_minutos(15), "vendedor")  # respondeu
    assert await _candidatas(session) == []


async def test_opcao_b_cliente_calado(session: AsyncSession) -> None:
    c = await _cenario(session, transferido_em=_minutos(20))
    await _opcoes(session, c.loja_id, b=True, calado_min=15)

    assert await _candidatas(session) == [(c.loja_id, c.conversa_id)]
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None
    assert s.cliente_calado is True
    assert s.prazo_calado_min == 15
    assert s.transferido_em == _minutos(20)
    assert s.cliente_escreveu_desde_transferencia is False
    assert s.primeira_espera_em is None
    assert s.ultima_fala_vendedor_em is None


async def test_opcao_b_antes_do_prazo_nao_e_candidata(session: AsyncSession) -> None:
    c = await _cenario(session, transferido_em=_minutos(10))
    await _opcoes(session, c.loja_id, b=True, calado_min=15)
    assert await _candidatas(session) == []


async def test_opcao_b_desligada_nao_e_candidata(session: AsyncSession) -> None:
    c = await _cenario(session, transferido_em=_minutos(20))
    await _opcoes(session, c.loja_id, b=False)
    assert await _candidatas(session) == []
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None and s.cliente_calado is False


async def test_opcao_b_vendedor_falou_nao_e_candidata(session: AsyncSession) -> None:
    c = await _cenario(session, transferido_em=_minutos(20))
    await _opcoes(session, c.loja_id, b=True)
    await c.mensagem(_minutos(18), "vendedor")
    assert await _candidatas(session) == []


async def test_opcao_b_passou_de_12h_nao_e_candidata(session: AsyncSession) -> None:
    await _cenario(session, transferido_em=AGORA - timedelta(hours=13))
    assert await _candidatas(session) == []


async def test_opcao_b_nunca_desliga(session: AsyncSession) -> None:
    c = await _cenario(session, transferido_em=_minutos(20))
    await _opcoes(session, c.loja_id, prazo=None, b=True)
    assert await _candidatas(session) == []


async def test_opcoes_desligadas_igual_a_hoje(session: AsyncSession) -> None:
    """A e B desligadas: so a espera do cliente sem fala do vendedor e candidata."""
    espera = await _cenario(session)
    calado = await _cenario(session, transferido_em=_minutos(20))
    falou = await _cenario(session)
    for c in (espera, calado, falou):
        await _opcoes(session, c.loja_id, a=False, b=False)
    await espera.mensagem(_minutos(6), "cliente")
    await falou.mensagem(_minutos(20), "vendedor")
    await falou.mensagem(_minutos(8), "cliente")

    assert await _candidatas(session) == [(espera.loja_id, espera.conversa_id)]


async def test_sem_linha_de_config_usa_os_padroes_das_opcoes(session: AsyncSession) -> None:
    c = await _cenario(session)
    s = await LeituraRetornoSql(session).situacao(c.conversa_id, AGORA)
    assert s is not None
    assert (s.apos_fala_vendedor, s.cliente_calado, s.prazo_calado_min) == (True, True, 15)
