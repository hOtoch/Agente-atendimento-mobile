"""`CasosLiberacao` por id da loja (tela Lojas do admin): mesmas regras dos comandos por e-mail."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.application.auth.contas import UsuarioNaoEncontrado
from app.application.config.modelos import LojaNaoEncontrada
from app.application.onboarding.casos_de_uso import CasosLiberacao
from app.application.onboarding.memoria import (
    RepositorioOnboardingEmMemoria,
    SituacaoLojasEmMemoria,
)
from app.domain.onboarding import LiberacaoSemEnvio, SituacaoAgente, TransicaoInvalida

LOJA = uuid4()


def _casos(
    situacao: SituacaoAgente, email: str | None = "dono@x.com"
) -> tuple[CasosLiberacao, SituacaoLojasEmMemoria]:
    situacoes = SituacaoLojasEmMemoria()
    situacoes.adicionar(LOJA, "Loja X", email, situacao)
    return CasosLiberacao(situacoes, RepositorioOnboardingEmMemoria()), situacoes


async def _situacao(situacoes: SituacaoLojasEmMemoria) -> SituacaoAgente:
    atual = await situacoes.obter(LOJA)
    assert atual is not None
    return atual[0]


async def test_liberar_loja_que_enviou_o_onboarding() -> None:
    casos, situacoes = _casos(SituacaoAgente.AGUARDANDO_LIBERACAO)
    assert await casos.liberar_loja(LOJA, forcar=False) is SituacaoAgente.LIBERADO
    assert await _situacao(situacoes) is SituacaoAgente.LIBERADO


async def test_liberar_sem_envio_e_sem_forcar_recusa() -> None:
    casos, situacoes = _casos(SituacaoAgente.AGUARDANDO_ONBOARDING)
    with pytest.raises(LiberacaoSemEnvio):
        await casos.liberar_loja(LOJA, forcar=False)
    assert await _situacao(situacoes) is SituacaoAgente.AGUARDANDO_ONBOARDING


async def test_liberar_sem_envio_com_forcar_libera() -> None:
    casos, situacoes = _casos(SituacaoAgente.AGUARDANDO_ONBOARDING)
    assert await casos.liberar_loja(LOJA, forcar=True) is SituacaoAgente.LIBERADO
    assert await _situacao(situacoes) is SituacaoAgente.LIBERADO


async def test_suspender_loja_liberada() -> None:
    casos, situacoes = _casos(SituacaoAgente.LIBERADO)
    assert await casos.suspender_loja(LOJA) is SituacaoAgente.SUSPENSO
    assert await _situacao(situacoes) is SituacaoAgente.SUSPENSO


async def test_suspender_loja_que_ainda_nao_foi_liberada_e_transicao_invalida() -> None:
    casos, situacoes = _casos(SituacaoAgente.AGUARDANDO_LIBERACAO)
    with pytest.raises(TransicaoInvalida):
        await casos.suspender_loja(LOJA)
    assert await _situacao(situacoes) is SituacaoAgente.AGUARDANDO_LIBERACAO


async def test_loja_inexistente() -> None:
    casos, _ = _casos(SituacaoAgente.LIBERADO)
    with pytest.raises(LojaNaoEncontrada):
        await casos.liberar_loja(uuid4(), forcar=True)
    with pytest.raises(LojaNaoEncontrada):
        await casos.suspender_loja(uuid4())


async def test_email_do_dono() -> None:
    casos, _ = _casos(SituacaoAgente.LIBERADO)
    assert await casos.email_do_dono(LOJA) == "dono@x.com"


async def test_email_do_dono_loja_sem_dono_ou_inexistente() -> None:
    casos, _ = _casos(SituacaoAgente.LIBERADO, email=None)
    with pytest.raises(UsuarioNaoEncontrado):
        await casos.email_do_dono(LOJA)
    with pytest.raises(LojaNaoEncontrada):
        await casos.email_do_dono(uuid4())


async def test_os_comandos_por_email_continuam() -> None:
    casos, situacoes = _casos(SituacaoAgente.AGUARDANDO_LIBERACAO)
    assert await casos.liberar("dono@x.com") is SituacaoAgente.LIBERADO
    assert await casos.suspender("dono@x.com") is SituacaoAgente.SUSPENSO
