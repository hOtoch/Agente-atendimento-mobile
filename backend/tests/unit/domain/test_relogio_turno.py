"""Relogio do turno: loja aberta agora, proxima abertura e saudacao (hora local, sem fuso)."""

from __future__ import annotations

from datetime import datetime, time, timedelta

import pytest

from app.domain.relogio_turno import (
    INTERVALO_SAUDACAO,
    LojaAberta,
    LojaFechada,
    precisa_saudar,
    saudacao,
    situacao_loja,
)
from app.domain.retirada import HorarioFuncionamento

TODO_DIA = HorarioFuncionamento.de_mapa(
    {d: "09:00-18:00" for d in ("seg", "ter", "qua", "qui", "sex", "sab", "dom")}
)
QUINTA = datetime(2026, 12, 10)  # quinta-feira


def test_fechada_a_noite_abre_amanha() -> None:
    situacao = situacao_loja(TODO_DIA, QUINTA.replace(hour=20, minute=15))
    assert situacao == LojaFechada(datetime(2026, 12, 11, 9, 0))


def test_aberta_de_manha_fecha_as_18() -> None:
    assert situacao_loja(TODO_DIA, QUINTA.replace(hour=10)) == LojaAberta(time(18, 0))


def test_antes_de_abrir_abre_hoje() -> None:
    situacao = situacao_loja(TODO_DIA, QUINTA.replace(hour=7, minute=30))
    assert situacao == LojaFechada(datetime(2026, 12, 10, 9, 0))


def test_na_hora_de_abrir_esta_aberta_e_na_de_fechar_ja_fechou() -> None:
    assert situacao_loja(TODO_DIA, QUINTA.replace(hour=9)) == LojaAberta(time(18, 0))
    assert isinstance(situacao_loja(TODO_DIA, QUINTA.replace(hour=18)), LojaFechada)


def test_sabado_a_noite_pula_o_domingo_sem_horario() -> None:
    horarios = HorarioFuncionamento.de_mapa({"seg": "09:00-18:00", "sab": "09:00-14:00"})
    sabado = datetime(2026, 12, 12, 19, 0)
    assert situacao_loja(horarios, sabado) == LojaFechada(datetime(2026, 12, 14, 9, 0))


def test_dia_sem_horario_esta_fechado() -> None:
    horarios = HorarioFuncionamento.de_mapa({"seg": "09:00-18:00"})
    domingo = datetime(2026, 12, 13, 11, 0)
    assert situacao_loja(horarios, domingo) == LojaFechada(datetime(2026, 12, 14, 9, 0))


def test_loja_sem_horario_cadastrado_nao_afirma_nada() -> None:
    assert situacao_loja(HorarioFuncionamento.de_mapa({}), QUINTA.replace(hour=10)) is None
    assert situacao_loja(HorarioFuncionamento.de_mapa({"seg": "lixo"}), QUINTA) is None


@pytest.mark.parametrize(
    ("hora", "minuto", "esperada"),
    [
        (0, 0, "boa noite"),
        (4, 59, "boa noite"),
        (5, 0, "bom dia"),
        (11, 59, "bom dia"),
        (12, 0, "boa tarde"),
        (17, 59, "boa tarde"),
        (18, 0, "boa noite"),
        (23, 59, "boa noite"),
    ],
)
def test_saudacao_por_periodo(hora: int, minuto: int, esperada: str) -> None:
    assert saudacao(QUINTA.replace(hour=hora, minute=minuto)) == esperada


def test_primeira_mensagem_da_conversa_saude() -> None:
    assert precisa_saudar(None, QUINTA) is True


def test_5_minutos_depois_nao_saude() -> None:
    assert precisa_saudar(QUINTA, QUINTA + timedelta(minutes=5)) is False


def test_7_horas_depois_saude_e_6_horas_exatas_nao() -> None:
    assert precisa_saudar(QUINTA, QUINTA + timedelta(hours=7)) is True
    assert precisa_saudar(QUINTA, QUINTA + INTERVALO_SAUDACAO) is False
    assert timedelta(hours=6) == INTERVALO_SAUDACAO
