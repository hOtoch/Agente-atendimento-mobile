"""Horario de atendimento da IA (spec 034): funcao pura; relogio = parametro `agora` (local)."""

from __future__ import annotations

from datetime import datetime, time, timedelta

import pytest

from app.domain.horario_ia import (
    EVENTO_FORA_DO_HORARIO,
    EVENTO_RETOMOU_HORARIO,
    RETOMADA_MAXIMA,
    FaixaIa,
    HorarioIa,
    HorarioIaInvalido,
    SituacaoIa,
    ia_no_horario,
    inicio_do_fechamento,
)

COMERCIAL = FaixaIa(time(9, 0), time(18, 0))
# seg a sex 9h as 18h, sabado 9h as 13h, domingo fechado.
SEMANA = HorarioIa((COMERCIAL,) * 5 + (FaixaIa(time(9, 0), time(13, 0)), None))

# 2026-11-16 e segunda; 21 sabado; 22 domingo.
SEGUNDA = datetime(2026, 11, 16)


def em(dia: int, hora: int, minuto: int = 0) -> datetime:
    return SEGUNDA.replace(day=16 + dia, hour=hora, minute=minuto)


def test_constantes_do_contrato() -> None:
    assert timedelta(hours=72) == RETOMADA_MAXIMA
    assert EVENTO_FORA_DO_HORARIO == "ia_fora_do_horario"
    assert EVENTO_RETOMOU_HORARIO == "ia_retomou_horario"
    assert {s.value for s in SituacaoIa} == {"atende", "nao_liberada", "fora_do_horario"}


def test_vinte_e_quatro_horas_sempre_atende() -> None:
    h = HorarioIa.vinte_e_quatro_horas()
    assert h.dias is None
    assert ia_no_horario(h, em(6, 3, 0))
    assert ia_no_horario(h, em(0, 23, 59))


def test_dentro_e_fora_da_faixa_do_dia() -> None:
    assert ia_no_horario(SEMANA, em(0, 12))
    assert not ia_no_horario(SEMANA, em(0, 8, 59))
    assert not ia_no_horario(SEMANA, em(0, 20))


def test_inicio_inclusivo_e_fim_exclusivo() -> None:
    assert ia_no_horario(SEMANA, em(0, 9, 0))
    assert ia_no_horario(SEMANA, em(0, 17, 59))
    assert not ia_no_horario(SEMANA, em(0, 18, 0))


def test_meia_noite_e_23h59_ficam_fora_de_faixa_comercial() -> None:
    assert not ia_no_horario(SEMANA, em(1, 0, 0))
    assert not ia_no_horario(SEMANA, em(1, 23, 59))


def test_faixa_que_vai_ate_23h59_atende_ate_23h58() -> None:
    h = HorarioIa((FaixaIa(time(0, 0), time(23, 59)),) * 7)
    assert ia_no_horario(h, em(2, 0, 0))
    assert ia_no_horario(h, em(2, 23, 58))
    assert not ia_no_horario(h, em(2, 23, 59))


def test_domingo_fechado_e_sabado_com_faixa_propria() -> None:
    assert not ia_no_horario(SEMANA, em(6, 12))
    assert ia_no_horario(SEMANA, em(5, 12))
    assert not ia_no_horario(SEMANA, em(5, 14))


def test_virada_de_dia_usa_a_faixa_do_novo_dia() -> None:
    # sexta 17h59 atende; sabado 0h nao; sabado 9h atende.
    assert ia_no_horario(SEMANA, em(4, 17, 59))
    assert not ia_no_horario(SEMANA, em(5, 0, 0))
    assert ia_no_horario(SEMANA, em(5, 9, 0))


def test_inicio_do_fechamento_none_em_24h_e_no_horario() -> None:
    assert inicio_do_fechamento(HorarioIa.vinte_e_quatro_horas(), em(0, 3)) is None
    assert inicio_do_fechamento(SEMANA, em(0, 12)) is None


def test_inicio_do_fechamento_depois_do_expediente_e_o_fim_do_dia() -> None:
    assert inicio_do_fechamento(SEMANA, em(0, 20)) == em(0, 18)
    assert inicio_do_fechamento(SEMANA, em(1, 0, 0)) == em(0, 18)
    assert inicio_do_fechamento(SEMANA, em(0, 18, 0)) == em(0, 18)


def test_inicio_do_fechamento_antes_da_abertura_volta_ao_dia_anterior() -> None:
    assert inicio_do_fechamento(SEMANA, em(2, 8, 59)) == em(1, 18)


def test_inicio_do_fechamento_no_domingo_e_o_fim_do_sabado() -> None:
    assert inicio_do_fechamento(SEMANA, em(6, 12)) == em(5, 13)
    # segunda cedo: o periodo fechado comecou no sabado 13h (domingo fechado).
    assert inicio_do_fechamento(SEMANA, em(7, 7)) == em(5, 13)


def test_inicio_do_fechamento_procura_ate_8_dias_para_tras() -> None:
    so_quarta = HorarioIa((None, None, FaixaIa(time(9, 0), time(18, 0)), None, None, None, None))
    # terca seguinte, 10h: a ultima janela foi na quarta anterior (6 dias antes).
    assert inicio_do_fechamento(so_quarta, em(8, 10)) == em(2, 18)


def test_horario_com_quantidade_errada_de_dias_e_recusado() -> None:
    with pytest.raises(HorarioIaInvalido) as exc:
        HorarioIa((COMERCIAL,) * 6)
    assert exc.value.campo == "dias"


def test_horario_sem_nenhum_dia_aberto_e_recusado() -> None:
    with pytest.raises(HorarioIaInvalido) as exc:
        HorarioIa((None,) * 7)
    assert exc.value.campo == "dias"


@pytest.mark.parametrize(("inicio", "fim"), [(time(18, 0), time(9, 0)), (time(9, 0), time(9, 0))])
def test_inicio_nao_anterior_ao_fim_e_recusado_no_campo_do_dia(inicio: time, fim: time) -> None:
    dias = [COMERCIAL] * 7
    dias[3] = FaixaIa(inicio, fim)
    with pytest.raises(HorarioIaInvalido) as exc:
        HorarioIa(tuple(dias))
    assert exc.value.campo == "dias[3].fim"
