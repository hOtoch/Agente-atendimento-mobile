"""Depuracao do Simulador (#160): resumo do rastro e caso de uso (sem IO)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.canal import Canal
from app.application.handoff import LeadNaoEncontrado
from app.application.painel.casos_de_uso import CardLead, DetalheLead
from app.application.painel.portas import LeadRegistro
from app.application.painel.rastro import ConsultarRastro, TurnoRastro
from app.application.simulador.depuracao import (
    ConsultarDepuracao,
    LocalizadorLeadSimuladorFake,
    ResumoRastro,
    SessaoSimuladorNaoEncontrada,
    resumir_rastro,
)
from app.domain.kanban import Etapa

LOJA = UUID(int=1)
LEAD = UUID(int=2)
AGORA = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)


def _turno(
    rodada: int, custo: str | None = None, chamadas: list[dict[str, Any]] | None = None
) -> TurnoRastro:
    return TurnoRastro(
        id=UUID(int=100 + rodada),
        conversa_id=UUID(int=3),
        rodada=rodada,
        criado_em=AGORA,
        dados={"custo_usd": custo, "chamadas_llm": chamadas or []},
    )


def _chamada(entrada: int | None, saida: int | None, custo: str | None) -> dict[str, Any]:
    return {"entrada": entrada, "saida": saida, "custo_usd": custo}


def test_resumo_soma_turnos() -> None:
    turnos = [
        _turno(1, "0.004", [_chamada(100, 10, "0.004")]),
        _turno(2, "0.006", [_chamada(200, 20, "0.003"), _chamada(50, None, "0.003")]),
        _turno(3, "0.005", [_chamada(None, 5, "0.005")]),
    ]
    resumo = resumir_rastro(turnos)
    assert resumo == ResumoRastro(
        rodadas=3,
        custo_usd=Decimal("0.015"),
        custo_parcial=False,
        tokens_entrada=350,
        tokens_saida=35,
    )


def test_resumo_vazio_e_zerado() -> None:
    assert resumir_rastro([]) == ResumoRastro(0, Decimal("0"), False, 0, 0)


def test_custo_parcial() -> None:
    turnos = [
        _turno(1, "0.004", [_chamada(10, 1, "0.004")]),
        _turno(2, None, [_chamada(10, 1, None)]),
    ]
    resumo = resumir_rastro(turnos)
    assert resumo.custo_parcial is True
    assert resumo.custo_usd == Decimal("0.004")
    assert resumo.rodadas == 2


def test_custo_com_seis_casas_half_up() -> None:
    turnos = [_turno(1, "0.0000005"), _turno(2, "0.0000004")]
    assert resumir_rastro(turnos).custo_usd == Decimal("0.000001")


def test_turno_sem_chaves_conta_so_a_rodada() -> None:
    turno = TurnoRastro(UUID(int=9), UUID(int=3), 1, AGORA, {})
    assert resumir_rastro([turno]) == ResumoRastro(1, Decimal("0"), False, 0, 0)


class _Sessoes:
    def __init__(self, registradas: set[tuple[UUID, str]]) -> None:
        self._registradas = registradas

    async def registrar(self, loja_id: UUID, sessao: str) -> None:
        self._registradas.add((loja_id, sessao))

    async def e_simulador(self, loja_id: UUID, sessao: str) -> bool:
        return (loja_id, sessao) in self._registradas


def _lead() -> LeadRegistro:
    return LeadRegistro(
        id=LEAD,
        loja_id=LOJA,
        conversa_id=None,
        nome=None,
        telefone="s1",
        canal=Canal.WEBCHAT,
        etapa=Etapa.NOVO_CONTATO,
        etapa_desde=AGORA,
        dono="ia",
        vendedor_id=None,
        vendedor_nome=None,
        criado_em=AGORA,
        estado=EstadoAtendimento(handoff_solicitado=True, motivo_handoff="teste"),
    )


def _detalhe() -> DetalheLead:
    lead = _lead()
    card = CardLead(
        id=lead.id,
        nome=None,
        telefone=lead.telefone,
        canal=lead.canal,
        etapa=lead.etapa,
        etapa_desde=lead.etapa_desde,
        dono="ia",
        vendedor_id=None,
        vendedor_nome=None,
        aparelho_desejado=None,
        valor_estimado=None,
        criado_em=lead.criado_em,
    )
    return DetalheLead(
        card=card,
        ficha={},
        pendencias=[],
        mensagens=[],
        eventos=[],
        proposta=None,
        handoff_solicitado=True,
        motivo_handoff="teste",
        resumo_handoff=None,
    )


class _Painel:
    async def detalhe(self, loja_id: UUID, lead_id: UUID) -> DetalheLead:
        if (loja_id, lead_id) != (LOJA, LEAD):
            raise LeadNaoEncontrado(lead_id)
        return _detalhe()

    async def obter_lead(self, loja_id: UUID, lead_id: UUID) -> LeadRegistro | None:
        return _lead() if (loja_id, lead_id) == (LOJA, LEAD) else None


class _Leitor:
    def __init__(self, turnos: list[TurnoRastro]) -> None:
        self._turnos = turnos

    async def lead_existe(self, loja_id: UUID, lead_id: UUID) -> bool:
        return (loja_id, lead_id) == (LOJA, LEAD)

    async def listar(self, loja_id: UUID, lead_id: UUID, limite: int) -> list[TurnoRastro]:
        return list(self._turnos)[-limite:]


def _caso(
    *,
    registrada: bool = True,
    lead: UUID | None = LEAD,
    turnos: list[TurnoRastro] | None = None,
) -> ConsultarDepuracao:
    sessoes = _Sessoes({(LOJA, "s1")} if registrada else set())
    localizador = LocalizadorLeadSimuladorFake({(LOJA, "s1"): lead} if lead else {})
    return ConsultarDepuracao(
        sessoes, localizador, _Painel(), ConsultarRastro(_Leitor(turnos or []))
    )


async def test_sem_lead() -> None:
    dep = await _caso(lead=None).consultar(LOJA, "s1")
    assert dep.lead_id is None
    assert dep.detalhe is None
    assert dep.estado is None
    assert dep.turnos == []
    assert dep.resumo == ResumoRastro(0, Decimal("0"), False, 0, 0)


async def test_sessao_nao_registrada() -> None:
    with pytest.raises(SessaoSimuladorNaoEncontrada):
        await _caso(registrada=False).consultar(LOJA, "s1")


async def test_turnos_mais_recente_primeiro() -> None:
    turnos = [_turno(1, "0.004"), _turno(2, "0.006")]  # o leitor devolve cronologico
    dep = await _caso(turnos=turnos).consultar(LOJA, "s1")
    assert dep.lead_id == LEAD
    assert [t.rodada for t in dep.turnos] == [2, 1]
    assert dep.detalhe == _detalhe()
    assert (
        dep.estado == EstadoAtendimento(handoff_solicitado=True, motivo_handoff="teste").para_dict()
    )
    assert dep.resumo.rodadas == 2
    assert dep.resumo.custo_usd == Decimal("0.010")


async def test_lead_sem_turnos_tem_resumo_zerado() -> None:
    dep = await _caso(turnos=[]).consultar(LOJA, "s1")
    assert dep.lead_id == LEAD
    assert dep.detalhe is not None
    assert dep.turnos == []
    assert dep.resumo.rodadas == 0


class _PainelLeadSomeNoDetalhe(_Painel):
    """Lead existe em `obter_lead`, mas some antes de `detalhe` ("Recomecar do zero")."""

    async def detalhe(self, loja_id: UUID, lead_id: UUID) -> DetalheLead:
        raise LeadNaoEncontrado(lead_id)


class _LeitorLeadSome(_Leitor):
    """Lead apagado entre `obter_lead`/`detalhe` e `rastro.listar`."""

    async def lead_existe(self, loja_id: UUID, lead_id: UUID) -> bool:
        return False


def _dep_vazia_esperada(dep: Any) -> None:
    assert dep.lead_id is None
    assert dep.detalhe is None
    assert dep.estado is None
    assert dep.turnos == []
    assert dep.resumo == ResumoRastro(0, Decimal("0"), False, 0, 0)


async def test_lead_apagado_antes_do_detalhe_devolve_vazia() -> None:
    caso = ConsultarDepuracao(
        _Sessoes({(LOJA, "s1")}),
        LocalizadorLeadSimuladorFake({(LOJA, "s1"): LEAD}),
        _PainelLeadSomeNoDetalhe(),
        ConsultarRastro(_Leitor([])),
    )
    _dep_vazia_esperada(await caso.consultar(LOJA, "s1"))


async def test_lead_apagado_antes_do_rastro_devolve_vazia() -> None:
    caso = ConsultarDepuracao(
        _Sessoes({(LOJA, "s1")}),
        LocalizadorLeadSimuladorFake({(LOJA, "s1"): LEAD}),
        _Painel(),
        ConsultarRastro(_LeitorLeadSome([_turno(1)])),
    )
    _dep_vazia_esperada(await caso.consultar(LOJA, "s1"))
