"""Leitura do rastro de um lead pelo painel (#108)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.application.handoff import LeadNaoEncontrado
from app.application.painel.rastro import ConsultarRastro, TurnoRastro

LOJA, LEAD = uuid4(), uuid4()


class LeitorFalso:
    def __init__(self, turnos: list[TurnoRastro], leads: set[tuple[UUID, UUID]]) -> None:
        self.turnos = turnos
        self.leads = leads
        self.limites: list[int] = []

    async def lead_existe(self, loja_id: UUID, lead_id: UUID) -> bool:
        return (loja_id, lead_id) in self.leads

    async def listar(self, loja_id: UUID, lead_id: UUID, limite: int) -> list[TurnoRastro]:
        self.limites.append(limite)
        return self.turnos[-limite:]


def _turno(n: int, **dados: Any) -> TurnoRastro:
    return TurnoRastro(
        id=uuid4(),
        conversa_id=uuid4(),
        rodada=n,
        criado_em=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=n),
        dados=dados,
    )


async def test_lista_os_turnos_do_lead() -> None:
    turnos = [_turno(1), _turno(2)]
    casos = ConsultarRastro(LeitorFalso(turnos, {(LOJA, LEAD)}))
    assert await casos.listar(LOJA, LEAD) == turnos


async def test_lead_de_outra_loja_ou_inexistente_nao_e_encontrado() -> None:
    casos = ConsultarRastro(LeitorFalso([_turno(1)], {(LOJA, LEAD)}))
    with pytest.raises(LeadNaoEncontrado):
        await casos.listar(uuid4(), LEAD)
    with pytest.raises(LeadNaoEncontrado):
        await casos.listar(LOJA, uuid4())


async def test_o_limite_e_repassado() -> None:
    leitor = LeitorFalso([_turno(i) for i in range(5)], {(LOJA, LEAD)})
    assert len(await ConsultarRastro(leitor).listar(LOJA, LEAD, limite=2)) == 2
    assert leitor.limites == [2]
