"""Apoio dos testes do horario da IA (spec 034): horario falso, relogio e guarda montada."""

from __future__ import annotations

from datetime import UTC, datetime, time
from uuid import UUID

from app.application.onboarding import (
    GuardaLiberacao,
    SessoesSimuladorEmMemoria,
    SituacaoLojasEmMemoria,
)
from app.domain.horario_ia import FaixaIa, HorarioIa
from app.domain.onboarding import SituacaoAgente

SEGUNDA_A_SEXTA_9_18 = HorarioIa((FaixaIa(time(9), time(18)),) * 5 + (None, None))

# 2026-12-14 e segunda-feira. A hora local da loja e UTC-3.
DENTRO = datetime(2026, 12, 14, 15, 0, tzinfo=UTC)  # segunda, 12h local
FORA = datetime(2026, 12, 14, 22, 0, tzinfo=UTC)  # segunda, 19h local (fechou as 18h)
FORA_NO_MESMO_PERIODO = datetime(2026, 12, 15, 5, 0, tzinfo=UTC)  # terca, 2h local
FORA_NO_PERIODO_SEGUINTE = datetime(2026, 12, 15, 22, 0, tzinfo=UTC)  # terca, 19h local
FECHAMENTO_DA_SEGUNDA = datetime(2026, 12, 14, 21, 0, tzinfo=UTC)  # 18h local


class HorariosFalsos:
    def __init__(self, horario: HorarioIa | None = None) -> None:
        self.horario = horario or HorarioIa.vinte_e_quatro_horas()
        self.consultas = 0

    async def obter(self, loja_id: UUID) -> HorarioIa:
        self.consultas += 1
        return self.horario

    async def salvar(self, loja_id: UUID, horario: HorarioIa) -> None:
        self.horario = horario


class Relogio:
    def __init__(self, agora: datetime) -> None:
        self.valor = agora

    def __call__(self) -> datetime:
        return self.valor


def guarda_com_horario(
    loja_id: UUID,
    horario: HorarioIa | None,
    relogio: Relogio,
    situacao: SituacaoAgente = SituacaoAgente.LIBERADO,
    simulador: SessoesSimuladorEmMemoria | None = None,
) -> GuardaLiberacao:
    situacoes = SituacaoLojasEmMemoria()
    situacoes.adicionar(loja_id, "Loja", "d@x.com", situacao)
    return GuardaLiberacao(
        situacoes,
        simulador or SessoesSimuladorEmMemoria(),
        HorariosFalsos(horario),
        agora=relogio,
    )
