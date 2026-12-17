"""Configuracao do horario de funcionamento da loja em grade (spec 053): porta e caso de uso."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.application.config.modelos import ErroCampo, ErrosDeValidacao, LojaNaoEncontrada
from app.application.config.portas import RepositorioLojas
from app.application.horario_ia import EntradaDia
from app.domain.horario_loja import GradeLoja, HorarioLojaInvalido, texto_do_horario
from app.domain.retirada import FaixaHorario


class RepositorioHorarioLoja(Protocol):
    async def obter(self, loja_id: UUID) -> tuple[Mapping[str, str], str]:
        """`(horarios, observacao)` salvos; `({}, "")` se a loja ainda nao tem perfil."""
        ...

    async def salvar(self, loja_id: UUID, horarios: Mapping[str, str], observacao: str) -> None:
        """Grava so o horario (cria o perfil da loja se ainda nao existir)."""
        ...


@dataclass(frozen=True, slots=True)
class HorarioDaLoja:
    grade: GradeLoja | None
    """`None` = a loja ainda nao tem grade (so o texto antigo, ou nada)."""
    observacao: str
    texto_antigo: str | None
    """O texto livre salvo, formatado, quando nao e uma grade; `None` se vazio."""


@dataclass(frozen=True, slots=True)
class EntradaHorarioLoja:
    dias: tuple[EntradaDia, ...]
    observacao: str = ""


class ConfigurarHorarioLoja:
    def __init__(self, lojas: RepositorioLojas, repo: RepositorioHorarioLoja) -> None:
        self._lojas = lojas
        self._repo = repo

    async def obter(self, loja_id: UUID) -> HorarioDaLoja:
        await self._loja(loja_id)
        horarios, observacao = await self._repo.obter(loja_id)
        grade = GradeLoja.de_mapa(horarios, observacao)
        antigo = None if grade is not None else (texto_do_horario(horarios) or None)
        return HorarioDaLoja(grade, observacao, antigo)

    async def atualizar(self, loja_id: UUID, entrada: EntradaHorarioLoja) -> HorarioDaLoja:
        await self._loja(loja_id)
        grade = _montar(entrada)
        await self._repo.salvar(loja_id, grade.para_mapa(), grade.observacao)
        return HorarioDaLoja(grade, grade.observacao, None)

    async def _loja(self, loja_id: UUID) -> None:
        if not await self._lojas.existe(loja_id):
            raise LojaNaoEncontrada(loja_id)


def _montar(entrada: EntradaHorarioLoja) -> GradeLoja:
    faixas: list[FaixaHorario | None] = []
    for i, dia in enumerate(entrada.dias):
        if not dia.aberto:
            faixas.append(None)
            continue
        for nome, valor in (("inicio", dia.inicio), ("fim", dia.fim)):
            if valor is None:
                raise ErrosDeValidacao([ErroCampo(f"dias[{i}].{nome}", "Informe a hora.")])
        assert dia.inicio is not None and dia.fim is not None  # noqa: S101 (estreita o tipo)
        faixas.append(FaixaHorario(dia.inicio, dia.fim))
    try:
        return GradeLoja(tuple(faixas), entrada.observacao.strip())
    except HorarioLojaInvalido as exc:
        raise ErrosDeValidacao([ErroCampo(exc.campo, exc.mensagem)]) from exc
