"""Horario da IA na `GuardaLiberacao` (spec 034, SCRUM-203): situacao tipada e silencio."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.application.canal import Canal
from app.application.onboarding import (
    GuardaLiberacao,
    SessoesSimuladorEmMemoria,
    SituacaoLojasEmMemoria,
)
from app.domain.horario_ia import HorarioIa, SituacaoIa
from app.domain.onboarding import SituacaoAgente

from ..apoio_horario_ia import (
    DENTRO,
    FECHAMENTO_DA_SEGUNDA,
    FORA,
    FORA_NO_MESMO_PERIODO,
    SEGUNDA_A_SEXTA_9_18,
    Relogio,
    guarda_com_horario,
)

SESSAO = "sessao-do-simulador"


async def test_dentro_do_horario_atende_e_fora_cala() -> None:
    loja = uuid4()
    relogio = Relogio(DENTRO)
    guarda = guarda_com_horario(loja, SEGUNDA_A_SEXTA_9_18, relogio)

    assert await guarda.situacao_ia(loja, Canal.WHATSAPP, "5511") is SituacaoIa.ATENDE
    assert await guarda.ia_atende(loja, Canal.WHATSAPP, "5511")
    assert await guarda.loja_liberada(loja)

    relogio.valor = FORA
    assert await guarda.situacao_ia(loja, Canal.WHATSAPP, "5511") is SituacaoIa.FORA_DO_HORARIO
    assert not await guarda.ia_atende(loja, Canal.WHATSAPP, "5511")
    assert not await guarda.loja_liberada(loja)  # follow-up tambem espera o horario


async def test_loja_em_24h_atende_a_qualquer_hora() -> None:
    loja = uuid4()
    guarda = guarda_com_horario(loja, HorarioIa.vinte_e_quatro_horas(), Relogio(FORA))
    assert await guarda.situacao_ia(loja, Canal.WHATSAPP, "x") is SituacaoIa.ATENDE
    assert await guarda.loja_liberada(loja)


async def test_sem_repositorio_de_horario_o_comportamento_e_o_de_hoje() -> None:
    loja = uuid4()
    situacoes = SituacaoLojasEmMemoria()
    situacoes.adicionar(loja, "Loja", "d@x.com", SituacaoAgente.LIBERADO)
    guarda = GuardaLiberacao(situacoes, SessoesSimuladorEmMemoria())
    assert await guarda.situacao_ia(loja, Canal.WHATSAPP, "x") is SituacaoIa.ATENDE


@pytest.mark.parametrize(
    "situacao", [s for s in SituacaoAgente if s is not SituacaoAgente.LIBERADO]
)
async def test_nao_liberada_vem_antes_do_horario(situacao: SituacaoAgente) -> None:
    loja = uuid4()
    guarda = guarda_com_horario(loja, SEGUNDA_A_SEXTA_9_18, Relogio(FORA), situacao)
    assert await guarda.situacao_ia(loja, Canal.WHATSAPP, "x") is SituacaoIa.NAO_LIBERADA


async def test_loja_inexistente_conta_como_nao_liberada() -> None:
    guarda = guarda_com_horario(uuid4(), SEGUNDA_A_SEXTA_9_18, Relogio(DENTRO))
    assert await guarda.situacao_ia(uuid4(), Canal.WHATSAPP, "x") is SituacaoIa.NAO_LIBERADA


async def test_simulador_responde_fora_do_horario() -> None:
    loja = uuid4()
    sessoes = SessoesSimuladorEmMemoria()
    await sessoes.registrar(loja, SESSAO)
    guarda = guarda_com_horario(loja, SEGUNDA_A_SEXTA_9_18, Relogio(FORA), simulador=sessoes)

    assert await guarda.situacao_ia(loja, Canal.WEBCHAT, SESSAO) is SituacaoIa.ATENDE
    # o chat publico (outra sessao) e o WhatsApp seguem o horario
    assert await guarda.situacao_ia(loja, Canal.WEBCHAT, "outra") is SituacaoIa.FORA_DO_HORARIO
    assert await guarda.situacao_ia(loja, Canal.WHATSAPP, SESSAO) is SituacaoIa.FORA_DO_HORARIO


async def test_simulador_de_loja_nao_liberada_segue_atendendo() -> None:
    loja = uuid4()
    sessoes = SessoesSimuladorEmMemoria()
    await sessoes.registrar(loja, SESSAO)
    guarda = guarda_com_horario(
        loja, SEGUNDA_A_SEXTA_9_18, Relogio(FORA), SituacaoAgente.AGUARDANDO_LIBERACAO, sessoes
    )
    assert await guarda.situacao_ia(loja, Canal.WEBCHAT, SESSAO) is SituacaoIa.ATENDE


async def test_comandos_do_cliente_seguem_so_a_liberacao() -> None:
    loja = uuid4()
    guarda = guarda_com_horario(loja, SEGUNDA_A_SEXTA_9_18, Relogio(FORA))
    assert await guarda.ia_liberada(loja, Canal.WHATSAPP, "x")
    assert not await guarda.ia_atende(loja, Canal.WHATSAPP, "x")

    fechada = guarda_com_horario(
        loja, SEGUNDA_A_SEXTA_9_18, Relogio(DENTRO), SituacaoAgente.SUSPENSO
    )
    assert not await fechada.ia_liberada(loja, Canal.WHATSAPP, "x")


async def test_inicio_do_fechamento_em_utc() -> None:
    loja = uuid4()
    relogio = Relogio(DENTRO)
    guarda = guarda_com_horario(loja, SEGUNDA_A_SEXTA_9_18, relogio)
    assert await guarda.inicio_do_fechamento(loja) is None  # no horario

    relogio.valor = FORA
    assert await guarda.inicio_do_fechamento(loja) == FECHAMENTO_DA_SEGUNDA
    relogio.valor = FORA_NO_MESMO_PERIODO
    assert await guarda.inicio_do_fechamento(loja) == FECHAMENTO_DA_SEGUNDA


async def test_inicio_do_fechamento_e_none_em_24h() -> None:
    loja = uuid4()
    guarda = guarda_com_horario(loja, None, Relogio(FORA))
    assert await guarda.inicio_do_fechamento(loja) is None
