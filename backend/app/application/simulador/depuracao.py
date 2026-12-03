"""Depuracao do Simulador (#160): o que a barra mostra de uma sessao de teste.

Junta o lead da sessao (achado pelo localizador), o detalhe do painel, o estado bruto e o
rastro dos turnos (mais recente primeiro), com um resumo de custo/tokens somado em `Decimal`.
Sem IO proprio: tudo vem pelas portas.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Protocol
from uuid import UUID

from app.application.handoff import LeadNaoEncontrado
from app.application.onboarding.portas import SessoesSimulador
from app.application.painel.casos_de_uso import DetalheLead
from app.application.painel.portas import LeadRegistro
from app.application.painel.rastro import ConsultarRastro, TurnoRastro

_SEIS_CASAS = Decimal("0.000001")


@dataclass(frozen=True, slots=True)
class ResumoRastro:
    rodadas: int
    custo_usd: Decimal
    """Soma dos turnos com custo; `Decimal("0")` sem nenhum."""
    custo_parcial: bool
    """True se alguma chamada ao LLM de algum turno veio sem preco (`custo_usd` nulo)."""
    tokens_entrada: int
    tokens_saida: int


def _decimal(valor: Any) -> Decimal | None:
    if valor is None:
        return None
    try:
        return Decimal(str(valor))
    except InvalidOperation:
        return None


def _inteiro(valor: Any) -> int:
    return int(valor) if isinstance(valor, int | float) and not isinstance(valor, bool) else 0


def resumir_rastro(turnos: Sequence[TurnoRastro]) -> ResumoRastro:
    custo = Decimal(0)
    parcial = False
    entrada = saida = 0
    for turno in turnos:
        total = _decimal(turno.dados.get("custo_usd"))
        if total is not None:
            custo += total
        for chamada in turno.dados.get("chamadas_llm") or []:
            if _decimal(chamada.get("custo_usd")) is None:
                parcial = True
            entrada += _inteiro(chamada.get("entrada"))
            saida += _inteiro(chamada.get("saida"))
    return ResumoRastro(
        rodadas=len(turnos),
        custo_usd=custo.quantize(_SEIS_CASAS, rounding=ROUND_HALF_UP),
        custo_parcial=parcial,
        tokens_entrada=entrada,
        tokens_saida=saida,
    )


class LocalizadorLeadSimulador(Protocol):
    async def lead_da_sessao(self, loja_id: UUID, sessao: str) -> UUID | None:
        """Lead webchat cujo contato (`leads.telefone`) e a sessao; None se ainda nao existe."""
        ...


class LocalizadorLeadSimuladorFake:
    """Localizador em memoria: `{(loja_id, sessao): lead_id}`."""

    def __init__(self, leads: Mapping[tuple[UUID, str], UUID] | None = None) -> None:
        self._leads = dict(leads or {})

    async def lead_da_sessao(self, loja_id: UUID, sessao: str) -> UUID | None:
        return self._leads.get((loja_id, sessao))


class PainelDepuracao(Protocol):
    """`CasosPainel` e o repositorio do painel satisfazem, juntos, esta porta (ver composicao)."""

    async def detalhe(self, loja_id: UUID, lead_id: UUID) -> DetalheLead: ...

    async def obter_lead(self, loja_id: UUID, lead_id: UUID) -> LeadRegistro | None: ...


@dataclass(frozen=True, slots=True)
class Depuracao:
    lead_id: UUID | None
    detalhe: DetalheLead | None
    estado: dict[str, Any] | None
    """`EstadoAtendimento.para_dict()` do lead."""
    turnos: list[TurnoRastro]
    """Mais recente primeiro."""
    resumo: ResumoRastro


class SessaoSimuladorNaoEncontrada(Exception):
    """Sessao nao registrada no Simulador (a rota responde 404)."""


class ConsultarDepuracao:
    def __init__(
        self,
        simulador: SessoesSimulador,
        localizador: LocalizadorLeadSimulador,
        painel: PainelDepuracao,
        rastro: ConsultarRastro,
    ) -> None:
        self._simulador = simulador
        self._localizador = localizador
        self._painel = painel
        self._rastro = rastro

    async def consultar(self, loja_id: UUID, sessao: str) -> Depuracao:
        if not await self._simulador.e_simulador(loja_id, sessao):
            raise SessaoSimuladorNaoEncontrada(sessao)
        lead_id = await self._localizador.lead_da_sessao(loja_id, sessao)
        if lead_id is None:
            return _vazia()
        lead = await self._painel.obter_lead(loja_id, lead_id)
        if lead is None:
            return _vazia()
        try:
            detalhe = await self._painel.detalhe(loja_id, lead_id)
            turnos = list(reversed(await self._rastro.listar(loja_id, lead_id)))
        except LeadNaoEncontrado:
            # "Recomecar do zero" apagou o lead no meio da consulta: barra vazia, nao 404.
            return _vazia()
        return Depuracao(
            lead_id=lead_id,
            detalhe=detalhe,
            estado=lead.estado.para_dict(),
            turnos=turnos,
            resumo=resumir_rastro(turnos),
        )


def _vazia() -> Depuracao:
    return Depuracao(None, None, None, [], resumir_rastro([]))
