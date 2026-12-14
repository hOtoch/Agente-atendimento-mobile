"""IA calada fora do horario (spec 034, SCRUM-203): sem resposta, com evento e aviso ao vendedor."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from app.application.agente.conversa_portas import EventoRegistrado
from app.application.handoff import CasosHandoff, ResumoHandoff
from app.domain.horario_ia import EVENTO_FORA_DO_HORARIO
from app.domain.onboarding import SituacaoAgente

from ..apoio_horario_ia import (
    DENTRO,
    FORA,
    FORA_NO_MESMO_PERIODO,
    FORA_NO_PERIODO_SEGUINTE,
    SEGUNDA_A_SEXTA_9_18,
    Relogio,
    guarda_com_horario,
)
from .apoio_processar import Cenario, criar_cenario, texto


class EventosComHora:
    """Registra os eventos com a hora do relogio e responde "ja avisou neste periodo?"."""

    def __init__(self, relogio: Relogio) -> None:
        self._relogio = relogio
        self.registrados: list[EventoRegistrado] = []
        self.horas: list[datetime] = []

    async def registrar(
        self, loja_id: UUID, lead_id: UUID, tipo: str, payload: dict[str, Any]
    ) -> None:
        self.registrados.append(EventoRegistrado(loja_id, lead_id, tipo, payload))
        self.horas.append(self._relogio())

    async def ja_avisou_desde(self, loja_id: UUID, lead_id: UUID, desde: datetime) -> bool:
        return any(
            e.tipo == EVENTO_FORA_DO_HORARIO
            and e.lead_id == lead_id
            and e.payload.get("avisou") is True
            and hora >= desde
            for e, hora in zip(self.registrados, self.horas, strict=True)
        )

    def fora_do_horario(self) -> list[dict[str, Any]]:
        return [e.payload for e in self.registrados if e.tipo == EVENTO_FORA_DO_HORARIO]


class AvisoGravador:
    def __init__(self, *, falhar: bool = False) -> None:
        self.falhar = falhar
        self.resumos: list[ResumoHandoff] = []

    async def handoff_solicitado(self, loja_id: UUID, lead_id: UUID, resumo: ResumoHandoff) -> None:
        self.resumos.append(resumo)
        if self.falhar:
            raise RuntimeError("WhatsApp fora do ar")


async def _cenario(
    agora: datetime = FORA,
    *,
    aviso: AvisoGravador | None = None,
    dono: str = "ia",
) -> tuple[Cenario, Relogio, EventosComHora, AvisoGravador]:
    c = await criar_cenario(
        [texto("Oi! Como posso ajudar?"), texto("Segunda resposta.")], dono=dono
    )
    relogio = Relogio(agora)
    eventos = EventosComHora(relogio)
    aviso = aviso or AvisoGravador()
    c.caso._guarda = guarda_com_horario(
        c.loja_id, SEGUNDA_A_SEXTA_9_18, relogio, SituacaoAgente.LIBERADO
    )
    c.caso._eventos = eventos
    c.caso._avisos_fora_do_horario = eventos
    c.caso._handoff = CasosHandoff(
        repo=c.painel_repo,
        publicador=c.painel,
        transcricao=c.transcricao,
        atendimento=c.atendimento,
        llm=c.llm,
        aviso=aviso,
    )
    return c, relogio, eventos, aviso


async def _sem_novas(c: Cenario) -> bool:
    cursor = await c.transcricao.consumido_ate(c.conversa_id)
    return await c.conversas.entradas_novas(c.conversa_id, cursor) == []


async def test_fora_do_horario_nao_responde_consome_e_grava_o_evento() -> None:
    c, _, eventos, _ = await _cenario()
    await c.turno("oi, tem iphone 16?")

    assert c.llm.chamadas == []
    assert c.canal.enviadas == []
    assert await _sem_novas(c)
    assert eventos.fora_do_horario() == [{"avisou": True}]


async def test_avisa_o_vendedor_sem_transferir_e_sem_llm() -> None:
    c, _, _, aviso = await _cenario()
    await c.turno("oi, tem iphone 16?")

    assert len(aviso.resumos) == 1
    resumo = aviso.resumos[0]
    assert resumo.conversa_com_ia is True  # a conversa nao muda de dono
    assert "fora do horário" in resumo.motivo
    assert resumo.observacoes is None  # so o resumo estruturado, sem LLM
    assert c.llm.chamadas == []
    assert c.conversas._leads[c.lead_id].dono == "ia"


async def test_segunda_mensagem_no_mesmo_periodo_nao_avisa_de_novo() -> None:
    c, relogio, eventos, aviso = await _cenario()
    await c.turno("oi")
    relogio.valor = FORA_NO_MESMO_PERIODO  # madrugada da terca: o mesmo periodo fechado
    await c.turno("alguem ai?")

    assert len(aviso.resumos) == 1
    assert eventos.fora_do_horario() == [{"avisou": True}, {"avisou": False}]
    assert c.canal.enviadas == []


async def test_no_periodo_fechado_seguinte_avisa_de_novo() -> None:
    c, relogio, eventos, aviso = await _cenario()
    await c.turno("oi")
    relogio.valor = FORA_NO_PERIODO_SEGUINTE  # terca 19h: fechou de novo as 18h
    await c.turno("e entao?")

    assert len(aviso.resumos) == 2
    assert eventos.fora_do_horario() == [{"avisou": True}, {"avisou": True}]


async def test_falha_no_aviso_nao_e_fatal_e_tenta_de_novo_na_proxima() -> None:
    aviso = AvisoGravador(falhar=True)
    c, _, eventos, _ = await _cenario(aviso=aviso)
    await c.turno("oi")

    # o `CasosHandoff` engole a falha do gancho; o turno termina calado e consumido
    assert await _sem_novas(c)
    assert c.canal.enviadas == []
    assert len(eventos.fora_do_horario()) == 1
    assert len(aviso.resumos) == 1


async def test_falha_levantada_pelo_handoff_nao_derruba_o_turno() -> None:
    c, _, eventos, _ = await _cenario()

    async def quebra(*_: Any, **__: Any) -> object:
        raise RuntimeError("banco caiu")

    c.caso._handoff.avisar_sem_transferir = quebra  # type: ignore[union-attr,method-assign]
    await c.turno("oi")

    assert await _sem_novas(c)
    assert eventos.fora_do_horario() == [{"avisou": False}]  # sem aviso: tenta na proxima


async def test_dentro_do_horario_responde_normalmente() -> None:
    c, _, eventos, aviso = await _cenario(DENTRO)
    await c.turno("oi")

    assert c.canal.textos == ["Oi! Como posso ajudar?"]
    assert eventos.fora_do_horario() == []
    assert aviso.resumos == []


async def test_conversa_com_o_vendedor_fora_do_horario_nao_gera_evento_nem_aviso() -> None:
    c, _, eventos, aviso = await _cenario(dono="vendedor")
    await c.turno("oi")

    assert eventos.fora_do_horario() == []
    assert aviso.resumos == []
    assert await _sem_novas(c)
