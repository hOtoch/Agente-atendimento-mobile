"""GuardaLiberacao: a trava unica do envio automatico."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from app.application.canal import Canal
from app.application.onboarding import (
    GuardaLiberacao,
    SessoesSimuladorEmMemoria,
    SituacaoLojasEmMemoria,
)
from app.domain.onboarding import SituacaoAgente

SESSAO = "sessao-do-simulador"


def _montar(
    situacao: SituacaoAgente | None,
) -> tuple[GuardaLiberacao, UUID, SessoesSimuladorEmMemoria]:
    situacoes = SituacaoLojasEmMemoria()
    loja = uuid4()
    if situacao is not None:
        situacoes.adicionar(loja, "Loja", "d@x.com", situacao)
    simulador = SessoesSimuladorEmMemoria()
    return GuardaLiberacao(situacoes, simulador), loja, simulador


@pytest.mark.parametrize("canal", list(Canal))
async def test_liberada_atende_em_qualquer_canal(canal: Canal) -> None:
    guarda, loja, _ = _montar(SituacaoAgente.LIBERADO)
    assert await guarda.ia_atende(loja, canal, "551199")
    assert await guarda.loja_liberada(loja)


@pytest.mark.parametrize(
    "situacao",
    [
        SituacaoAgente.AGUARDANDO_ONBOARDING,
        SituacaoAgente.AGUARDANDO_LIBERACAO,
        SituacaoAgente.SUSPENSO,
    ],
)
async def test_nao_liberada_cala_a_ia(situacao: SituacaoAgente) -> None:
    guarda, loja, simulador = _montar(situacao)
    assert not await guarda.ia_atende(loja, Canal.WHATSAPP, "551199")
    assert not await guarda.ia_atende(loja, Canal.INSTAGRAM, "x")
    assert not await guarda.ia_atende(loja, Canal.WEBCHAT, SESSAO)  # chat publico
    assert not await guarda.loja_liberada(loja)
    await simulador.registrar(loja, SESSAO)
    assert not await guarda.loja_liberada(loja)  # follow-up ignora o simulador


async def test_simulador_responde_antes_de_liberar() -> None:
    guarda, loja, simulador = _montar(SituacaoAgente.AGUARDANDO_ONBOARDING)
    await simulador.registrar(loja, SESSAO)
    assert await guarda.ia_atende(loja, Canal.WEBCHAT, SESSAO)
    assert not await guarda.ia_atende(loja, Canal.WEBCHAT, "outra-sessao")


async def test_simulador_so_vale_no_webchat() -> None:
    guarda, loja, simulador = _montar(SituacaoAgente.SUSPENSO)
    await simulador.registrar(loja, SESSAO)
    assert not await guarda.ia_atende(loja, Canal.WHATSAPP, SESSAO)
    assert simulador.consultas == []
    assert await guarda.ia_atende(loja, Canal.WEBCHAT, SESSAO)
    assert simulador.consultas == [(loja, SESSAO)]


async def test_simulador_de_outra_loja_nao_vale() -> None:
    guarda, loja, simulador = _montar(SituacaoAgente.AGUARDANDO_LIBERACAO)
    await simulador.registrar(uuid4(), SESSAO)
    assert not await guarda.ia_atende(loja, Canal.WEBCHAT, SESSAO)


async def test_loja_inexistente_nao_e_liberada() -> None:
    guarda, loja, simulador = _montar(None)
    await simulador.registrar(loja, SESSAO)
    assert not await guarda.ia_atende(loja, Canal.WHATSAPP, "x")
    assert not await guarda.ia_atende(loja, Canal.WEBCHAT, SESSAO)
    assert not await guarda.loja_liberada(loja)
