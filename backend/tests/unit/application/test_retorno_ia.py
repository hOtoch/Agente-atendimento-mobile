"""RetornarIA: a IA volta sozinha quando o vendedor nao responde (fakes de leitura e handoff)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.application.agendamento import AgendadorEmMemoria, TravaEmMemoria
from app.application.agente.conversa_portas import (
    DONO_VENDEDOR,
    ConversasEmMemoria,
    EventosEmMemoria,
)
from app.application.agente.transcricao import CursorEntrada, RepositorioTranscricaoEmMemoria
from app.application.canal import Canal
from app.application.config.modelos import PerfilLoja
from app.application.handoff import MOTIVO_IA_RETORNOU, ConflitoDono
from app.application.onboarding import (
    GuardaLiberacao,
    SessoesSimuladorEmMemoria,
    SituacaoLojasEmMemoria,
)
from app.application.relogio import RelogioFalso
from app.application.retorno_ia import RetornarIA
from app.domain.onboarding import SituacaoAgente
from app.domain.retorno_ia import SituacaoEspera

LOJA = uuid4()
LEAD = uuid4()
# quinta 2026-12-03, 12:00 em Sao Paulo (UTC-3)
AGORA = datetime(2026, 12, 3, 15, 0, tzinfo=UTC)
HORARIOS = {d: "09:00-18:00" for d in ("seg", "ter", "qua", "qui", "sex")}


class LeituraFalsa:
    def __init__(self, situacao: SituacaoEspera | None) -> None:
        self.situacao_atual = situacao
        self.chamadas = 0

    async def candidatas(self, agora: datetime) -> list[tuple[UUID, UUID]]:
        return []

    async def situacao(self, conversa_id: UUID, agora: datetime) -> SituacaoEspera | None:
        self.chamadas += 1
        return self.situacao_atual


@dataclass
class HandoffFalso:
    chamadas: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    conflito: bool = False
    falha_no_aviso: bool = False

    async def devolver(
        self, loja_id: UUID, lead_id: UUID, *, automatico: bool = False,
        frase_retorno: str | None = None,
    ) -> object:  # fmt: skip
        if self.conflito:
            raise ConflitoDono("ja e da IA")
        self.chamadas.append(
            ("devolver", {"lead": lead_id, "automatico": automatico, "frase": frase_retorno})
        )
        return object()

    async def avisar_sem_transferir(self, loja_id: UUID, lead_id: UUID, motivo: str) -> object:
        if self.falha_no_aviso:
            raise ConnectionError("whatsapp fora")
        self.chamadas.append(("avisar", {"lead": lead_id, "motivo": motivo}))
        return object()


class PerfisFalsos:
    def __init__(self, horarios: dict[str, str] | None) -> None:
        self.horarios = horarios

    async def obter_perfil(self, loja_id: UUID) -> PerfilLoja | None:
        if self.horarios is None:
            return None
        return PerfilLoja(
            nome_exibicao="Loja",
            tom_de_voz="",
            endereco="Rua A, 1",
            horarios=self.horarios,
            whatsapp_contato="",
        )


def _situacao(**kw: Any) -> SituacaoEspera:
    """Opcoes A e B desligadas (o `RetornarIA` so as usa a partir do SCRUM-187)."""
    base: dict[str, Any] = {
        "dono_vendedor": True,
        "transferido_em": None,
        "ultima_fala_vendedor_em": None,
        "primeira_espera_em": AGORA - timedelta(minutes=5),
        "cliente_escreveu_desde_transferencia": True,
        "prazo_min": 5,
        "apos_fala_vendedor": False,
        "cliente_calado": False,
        "prazo_calado_min": 15,
    }
    if kw.pop("vendedor_falou_desde_transferencia", False):
        base["ultima_fala_vendedor_em"] = AGORA
    base.update(kw)
    return SituacaoEspera(**base)


@dataclass
class Ambiente:
    caso: RetornarIA
    conversa_id: UUID
    leitura: LeituraFalsa
    handoff: HandoffFalso
    eventos: EventosEmMemoria
    agendador: AgendadorEmMemoria
    trava: TravaEmMemoria
    transcricao: RepositorioTranscricaoEmMemoria
    conversas: ConversasEmMemoria
    relogio: RelogioFalso
    agora: list[datetime] = field(default_factory=lambda: [AGORA])


def _guarda(situacao: SituacaoAgente) -> GuardaLiberacao:
    situacoes = SituacaoLojasEmMemoria()
    situacoes.adicionar(LOJA, "Loja", "d@x.com", situacao)
    return GuardaLiberacao(situacoes, SessoesSimuladorEmMemoria())


def _ambiente(
    situacao: SituacaoEspera | None = None,
    *,
    horarios: dict[str, str] | None = HORARIOS,
    guarda: GuardaLiberacao | None = None,
    agora: datetime = AGORA,
) -> Ambiente:
    conversas = ConversasEmMemoria()
    conversa_id = conversas.criar_conversa(
        loja_id=LOJA, lead_id=LEAD, canal=Canal.WHATSAPP, contato="5511", dono=DONO_VENDEDOR
    )
    leitura = LeituraFalsa(situacao or _situacao(primeira_espera_em=agora - timedelta(minutes=5)))
    handoff = HandoffFalso()
    eventos = EventosEmMemoria()
    relogio = RelogioFalso()
    agendador = AgendadorEmMemoria(relogio)
    trava = TravaEmMemoria(relogio)
    transcricao = RepositorioTranscricaoEmMemoria()
    caso = RetornarIA(
        conversas=conversas,
        leitura=leitura,
        handoff=handoff,
        transcricao=transcricao,
        perfis=PerfisFalsos(horarios),
        eventos=eventos,
        agendador=agendador,
        trava=trava,
        agora=lambda: agora,
        guarda=guarda,
    )
    return Ambiente(caso, conversa_id, leitura, handoff, eventos, agendador, trava, transcricao,
                    conversas, relogio)  # fmt: skip


async def test_devolve_agenda_e_avisa() -> None:
    a = _ambiente()

    assert await a.caso(a.conversa_id) is True

    assert [c[0] for c in a.handoff.chamadas] == ["devolver", "avisar"]
    devolucao = a.handoff.chamadas[0][1]
    assert devolucao["automatico"] is True
    assert devolucao["frase"] == "O vendedor está ocupado agora; enquanto isso eu sigo com você."
    assert a.handoff.chamadas[1][1] == {"lead": LEAD, "motivo": MOTIVO_IA_RETORNOU}
    (evento,) = a.eventos.registrados
    assert evento.tipo == "ia_retornou"
    assert evento.payload == {"minutos_espera": 5, "dentro_do_horario": True}
    assert (evento.loja_id, evento.lead_id) == (LOJA, LEAD)
    assert await a.agendador.pendente(a.conversa_id) is not None  # a IA vai responder


async def test_frase_fora_do_horario_amanha_9h() -> None:
    noite = datetime(2026, 12, 3, 1, 0, tzinfo=UTC)  # 22h de quarta em Sao Paulo
    a = _ambiente(_situacao(primeira_espera_em=noite - timedelta(minutes=7)), agora=noite)

    assert await a.caso(a.conversa_id) is True

    assert "amanhã às 9h" in a.handoff.chamadas[0][1]["frase"]
    assert a.eventos.registrados[0].payload == {"minutos_espera": 7, "dentro_do_horario": False}


async def test_frase_sem_horario_cadastrado() -> None:
    a = _ambiente(horarios=None)

    assert await a.caso(a.conversa_id) is True

    assert "assim que puder" in a.handoff.chamadas[0][1]["frase"]


@pytest.mark.parametrize(
    "situacao",
    [
        _situacao(vendedor_falou_desde_transferencia=True),
        _situacao(prazo_min=None),
        _situacao(dono_vendedor=False),
        _situacao(primeira_espera_em=None),
        _situacao(primeira_espera_em=AGORA - timedelta(minutes=4, seconds=59)),
    ],
    ids=["vendedor_falou", "prazo_nulo", "dono_ia", "sem_espera", "antes_do_prazo"],
)
async def test_sem_condicao_nao_faz_nada(situacao: SituacaoEspera) -> None:
    a = _ambiente(situacao)

    assert await a.caso(a.conversa_id) is True

    assert a.handoff.chamadas == []
    assert a.eventos.registrados == []
    assert await a.agendador.pendente(a.conversa_id) is None


async def test_situacao_inexistente_nao_faz_nada() -> None:
    a = _ambiente()
    a.leitura.situacao_atual = None
    assert await a.caso(a.conversa_id) is True
    assert a.handoff.chamadas == []


async def test_loja_nao_liberada_nao_envia_nada() -> None:
    a = _ambiente(guarda=_guarda(SituacaoAgente.AGUARDANDO_LIBERACAO))

    assert await a.caso(a.conversa_id) is True

    assert a.handoff.chamadas == []
    assert a.eventos.registrados == []


async def test_loja_liberada_volta() -> None:
    a = _ambiente(guarda=_guarda(SituacaoAgente.LIBERADO))
    assert await a.caso(a.conversa_id) is True
    assert [c[0] for c in a.handoff.chamadas] == ["devolver", "avisar"]


async def test_trava_ocupada_devolve_false_e_nao_le_nada() -> None:
    a = _ambiente()
    assert await a.trava.adquirir(a.conversa_id, 60.0)

    assert await a.caso(a.conversa_id) is False

    assert a.handoff.chamadas == []
    assert a.leitura.chamadas == 0


async def test_libera_a_trava_no_fim() -> None:
    a = _ambiente()
    await a.caso(a.conversa_id)
    assert await a.trava.adquirir(a.conversa_id, 60.0)  # livre de novo


async def test_libera_a_trava_mesmo_com_erro() -> None:
    a = _ambiente()

    async def quebra(*_: Any, **__: Any) -> object:
        raise RuntimeError("banco caiu")

    a.handoff.devolver = quebra  # type: ignore[method-assign]
    with pytest.raises(RuntimeError):
        await a.caso(a.conversa_id)
    assert await a.trava.adquirir(a.conversa_id, 60.0)


async def test_conflito_de_dono_nao_grava_evento_nem_agenda() -> None:
    a = _ambiente()
    a.handoff.conflito = True

    assert await a.caso(a.conversa_id) is True

    assert a.eventos.registrados == []
    assert await a.agendador.pendente(a.conversa_id) is None


async def test_falha_no_aviso_ao_vendedor_nao_desfaz_a_devolucao() -> None:
    a = _ambiente()
    a.handoff.falha_no_aviso = True

    assert await a.caso(a.conversa_id) is True

    assert [e.tipo for e in a.eventos.registrados] == ["ia_retornou"]
    assert await a.agendador.pendente(a.conversa_id) is not None


async def test_rebobina_o_cursor_para_a_ia_responder_o_que_ficou_pendente() -> None:
    a = _ambiente()
    entrada = a.conversas.adicionar_entrada(a.conversa_id, "tem o 16?")
    espera = a.conversas._conversas[a.conversa_id].entradas[0]
    # a rodada "dono vendedor" ja consumiu a entrada, sem responder
    await a.transcricao.marcar_consumidas(
        a.conversa_id, CursorEntrada(entrada.criado_em, entrada.id)
    )
    a.leitura.situacao_atual = replace(_situacao(), primeira_espera_em=espera.criado_em)
    a.caso._agora = lambda: espera.criado_em + timedelta(minutes=5)  # type: ignore[attr-defined]

    assert await a.caso(a.conversa_id) is True

    cursor = await a.transcricao.consumido_ate(a.conversa_id)
    pendentes = await a.conversas.entradas_novas(a.conversa_id, cursor)
    assert [e.id for e in pendentes] == [entrada.id]


async def test_nao_avanca_cursor_que_ja_esta_antes_da_espera() -> None:
    a = _ambiente()
    antigo = CursorEntrada(AGORA - timedelta(hours=1), uuid4())
    await a.transcricao.marcar_consumidas(a.conversa_id, antigo)

    await a.caso(a.conversa_id)

    assert await a.transcricao.consumido_ate(a.conversa_id) == antigo


async def test_restaura_o_cursor_se_a_devolucao_nao_cabe() -> None:
    a = _ambiente()
    depois = CursorEntrada(AGORA, uuid4())
    await a.transcricao.marcar_consumidas(a.conversa_id, depois)
    a.handoff.conflito = True

    await a.caso(a.conversa_id)

    assert await a.transcricao.consumido_ate(a.conversa_id) == depois
