"""Configuracao do horario de atendimento da IA (spec 034): porta e caso de uso."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import time
from typing import Literal, Protocol
from uuid import UUID

from app.application.config.modelos import ErroCampo, ErrosDeValidacao, LojaNaoEncontrada
from app.application.config.portas import RepositorioLojas
from app.domain.horario_ia import FaixaIa, HorarioIa, HorarioIaInvalido


class RepositorioHorarioIa(Protocol):
    async def obter(self, loja_id: UUID) -> HorarioIa:
        """Ultima gravacao; `HorarioIa.vinte_e_quatro_horas()` se a loja nunca configurou."""
        ...

    async def salvar(self, loja_id: UUID, horario: HorarioIa) -> None:
        """24h apaga a linha (sem linha = 24h)."""
        ...


@dataclass(frozen=True, slots=True)
class EntradaDia:
    aberto: bool
    inicio: time | None = None
    fim: time | None = None


@dataclass(frozen=True, slots=True)
class EntradaHorarioIa:
    modo: Literal["24h", "proprio"]
    dias: tuple[EntradaDia, ...] = ()
    """Ignorado em `24h`."""


class ConfigurarHorarioIa:
    def __init__(self, lojas: RepositorioLojas, repo: RepositorioHorarioIa) -> None:
        self._lojas = lojas
        self._repo = repo

    async def obter(self, loja_id: UUID) -> HorarioIa:
        await self._loja(loja_id)
        return await self._repo.obter(loja_id)

    async def atualizar(self, loja_id: UUID, entrada: EntradaHorarioIa) -> HorarioIa:
        await self._loja(loja_id)
        horario = _montar(entrada)
        await self._repo.salvar(loja_id, horario)
        return horario

    async def _loja(self, loja_id: UUID) -> None:
        if not await self._lojas.existe(loja_id):
            raise LojaNaoEncontrada(loja_id)


def _montar(entrada: EntradaHorarioIa) -> HorarioIa:
    if entrada.modo == "24h":
        return HorarioIa.vinte_e_quatro_horas()
    faixas: list[FaixaIa | None] = []
    for i, dia in enumerate(entrada.dias):
        if not dia.aberto:
            faixas.append(None)
            continue
        for nome, valor in (("inicio", dia.inicio), ("fim", dia.fim)):
            if valor is None:
                raise ErrosDeValidacao([ErroCampo(f"dias[{i}].{nome}", "Informe a hora.")])
        assert dia.inicio is not None and dia.fim is not None  # noqa: S101 (estreita o tipo)
        faixas.append(FaixaIa(dia.inicio, dia.fim))
    try:
        return HorarioIa(tuple(faixas))
    except HorarioIaInvalido as exc:
        raise ErrosDeValidacao([ErroCampo(exc.campo, exc.mensagem)]) from exc
