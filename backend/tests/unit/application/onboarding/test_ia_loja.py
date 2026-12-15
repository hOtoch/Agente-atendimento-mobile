"""Caso de uso da pausa da IA pelo dono (spec 044): ler e gravar sem mexer na liberacao."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.application.config.modelos import LojaNaoEncontrada
from app.application.onboarding.casos_de_uso import CasosLiberacao
from app.application.onboarding.ia_loja import CasosIaLoja
from app.application.onboarding.memoria import (
    RepositorioOnboardingEmMemoria,
    SituacaoLojasEmMemoria,
)
from app.domain.onboarding import SituacaoAgente

LOJA = uuid4()


def _montar(
    situacao: SituacaoAgente = SituacaoAgente.LIBERADO,
) -> tuple[CasosIaLoja, SituacaoLojasEmMemoria]:
    situacoes = SituacaoLojasEmMemoria()
    situacoes.adicionar(LOJA, "Loja X", "d@x.com", situacao)
    return CasosIaLoja(situacoes), situacoes


async def test_liberada_sem_pausa_esta_ligada() -> None:
    casos, _ = _montar()
    estado = await casos.ler(LOJA)
    assert (estado.situacao, estado.pausada, estado.ligada) == (
        SituacaoAgente.LIBERADO,
        False,
        True,
    )


async def test_pausar_desliga_e_religar_liga() -> None:
    casos, _ = _montar()
    estado = await casos.definir_pausa(LOJA, pausada=True)
    assert (estado.pausada, estado.ligada) == (True, False)
    assert (await casos.ler(LOJA)).ligada is False
    estado = await casos.definir_pausa(LOJA, pausada=False)
    assert (estado.pausada, estado.ligada) == (False, True)


@pytest.mark.parametrize(
    "situacao",
    [
        SituacaoAgente.AGUARDANDO_ONBOARDING,
        SituacaoAgente.AGUARDANDO_LIBERACAO,
        SituacaoAgente.SUSPENSO,
    ],
)
async def test_nao_liberada_nunca_esta_ligada_mas_a_pausa_e_gravada(
    situacao: SituacaoAgente,
) -> None:
    casos, _ = _montar(situacao)
    assert (await casos.ler(LOJA)).ligada is False
    estado = await casos.definir_pausa(LOJA, pausada=True)
    assert (estado.situacao, estado.pausada, estado.ligada) == (situacao, True, False)


async def test_loja_inexistente() -> None:
    casos, _ = _montar()
    with pytest.raises(LojaNaoEncontrada):
        await casos.ler(uuid4())
    with pytest.raises(LojaNaoEncontrada):
        await casos.definir_pausa(uuid4(), pausada=True)


async def test_suspender_e_liberar_pela_equipe_nao_mexem_na_pausa() -> None:
    casos, situacoes = _montar()
    await casos.definir_pausa(LOJA, pausada=True)
    equipe = CasosLiberacao(situacoes, RepositorioOnboardingEmMemoria())
    await equipe.suspender_loja(LOJA)
    assert (await casos.ler(LOJA)).pausada is True
    await equipe.liberar_loja(LOJA)
    estado = await casos.ler(LOJA)
    assert (estado.situacao, estado.pausada, estado.ligada) == (
        SituacaoAgente.LIBERADO,
        True,
        False,
    )
