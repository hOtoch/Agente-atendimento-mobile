"""Retirada na loja e entrega por motoboy: horario de funcionamento, recusas e sugestoes."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.domain.retirada import (
    HorarioFuncionamento,
    MotivoPeriodo,
    MotivoRetirada,
    Periodo,
    PeriodoInvalido,
    PeriodoValido,
    RetiradaInvalida,
    RetiradaValida,
    pergunta_da_retirada,
    periodo_da_hora,
    validar_entrega,
    validar_retirada,
)

# sexta-feira 2026-11-20, 10:00 (hora local da loja)
AGORA = datetime(2026, 11, 20, 10, 0)
HORARIOS = HorarioFuncionamento.de_mapa(
    {
        "seg": "09:00-18:00",
        "ter": "09:00-18:00",
        "qua": "09:00-18:00",
        "qui": "09:00-18:00",
        "sex": "09:00-18:00",
        "sab": "09:00-14:00",
    }
)
SEM_HORARIOS = HorarioFuncionamento.de_mapa({})


def retirada(quando: datetime, horarios: HorarioFuncionamento = HORARIOS, **kw: int):  # type: ignore[no-untyped-def]
    return validar_retirada(quando, horarios, AGORA, antecedencia_min=30, **kw)


# --- horario de funcionamento ---------------------------------------------------------------


def test_le_o_mapa_dia_faixa_da_loja() -> None:
    sabado = date(2026, 11, 21)
    domingo = date(2026, 11, 22)
    faixa = HORARIOS.faixa_do_dia(sabado)
    assert faixa is not None
    assert (faixa.abre, faixa.fecha) == (time(9, 0), time(14, 0))
    assert HORARIOS.faixa_do_dia(domingo) is None
    assert HORARIOS.cadastrado


def test_mapa_vazio_ou_ilegivel_vira_loja_sem_horarios() -> None:
    assert not SEM_HORARIOS.cadastrado
    assert not HorarioFuncionamento.de_mapa({"seg": "fechado", "sab": "de manhã"}).cadastrado


def test_aceita_o_dia_com_acento_ou_por_extenso_e_ignora_faixa_invertida() -> None:
    h = HorarioFuncionamento.de_mapa({"sáb": "8:30-12:00", "segunda": "18:00-09:00"})
    sabado = h.faixa_do_dia(date(2026, 11, 21))
    assert sabado is not None and sabado.abre == time(8, 30)
    assert h.faixa_do_dia(date(2026, 11, 23)) is None  # faixa invertida: fechado


# --- retirada na loja -----------------------------------------------------------------------


def test_horario_dentro_do_funcionamento_e_valido() -> None:
    r = retirada(datetime(2026, 11, 21, 10, 0))
    assert r == RetiradaValida(datetime(2026, 11, 21, 10, 0))
    assert not r.horario_a_confirmar


def test_primeiro_minuto_aberto_e_valido_e_o_da_hora_de_fechar_nao() -> None:
    assert isinstance(retirada(datetime(2026, 11, 23, 9, 0)), RetiradaValida)
    assert isinstance(retirada(datetime(2026, 11, 23, 17, 59)), RetiradaValida)
    r = retirada(datetime(2026, 11, 23, 18, 0))
    assert isinstance(r, RetiradaInvalida) and r.motivo is MotivoRetirada.FORA_DO_HORARIO


def test_passado_e_recusado() -> None:
    r = retirada(datetime(2026, 11, 20, 9, 0))
    assert isinstance(r, RetiradaInvalida) and r.motivo is MotivoRetirada.PASSADO
    assert r.sugestoes  # oferece horarios que ainda dao tempo
    assert all(s >= AGORA + timedelta(minutes=30) for s in r.sugestoes)


def test_ontem_e_recusado_como_passado() -> None:
    r = retirada(datetime(2026, 11, 19, 10, 0))
    assert isinstance(r, RetiradaInvalida) and r.motivo is MotivoRetirada.PASSADO


def test_antecedencia_minima() -> None:
    r = retirada(datetime(2026, 11, 20, 10, 20))
    assert isinstance(r, RetiradaInvalida) and r.motivo is MotivoRetirada.MUITO_CEDO
    assert isinstance(retirada(datetime(2026, 11, 20, 10, 30)), RetiradaValida)


def test_domingo_com_a_loja_fechada_oferece_dias_abertos() -> None:
    r = retirada(datetime(2026, 11, 22, 10, 0))
    assert isinstance(r, RetiradaInvalida) and r.motivo is MotivoRetirada.LOJA_FECHADA
    assert 1 <= len(r.sugestoes) <= 3
    assert all(s.weekday() != 6 for s in r.sugestoes)
    # as mais proximas do domingo: o sabado e a segunda
    assert {s.date() for s in r.sugestoes} >= {date(2026, 11, 21), date(2026, 11, 23)}
    assert all(s.time() == time(10, 0) for s in r.sugestoes)  # mantem o horario pedido


def test_horario_fora_do_funcionamento_sugere_o_mais_proximo_do_mesmo_dia() -> None:
    r = retirada(datetime(2026, 11, 21, 16, 0))  # sabado fecha as 14h
    assert isinstance(r, RetiradaInvalida) and r.motivo is MotivoRetirada.FORA_DO_HORARIO
    assert datetime(2026, 11, 21, 13, 30) in r.sugestoes


def test_antes_de_abrir_sugere_a_abertura() -> None:
    r = retirada(datetime(2026, 11, 23, 7, 0))
    assert isinstance(r, RetiradaInvalida)
    assert datetime(2026, 11, 23, 9, 0) in r.sugestoes


def test_data_alem_do_limite_e_recusada() -> None:
    longe = AGORA + timedelta(days=31)
    r = retirada(longe.replace(hour=10))
    assert isinstance(r, RetiradaInvalida) and r.motivo is MotivoRetirada.LONGE_DEMAIS
    limite = AGORA.date() + timedelta(days=30)
    assert r.sugestoes and all(s.date() <= limite for s in r.sugestoes)


def test_ultimo_dia_do_limite_ainda_vale_e_o_limite_e_configuravel() -> None:
    assert isinstance(retirada(datetime(2026, 12, 18, 10, 0)), RetiradaValida)  # sexta, +28 dias
    r = retirada(datetime(2026, 11, 27, 10, 0), max_dias=3)
    assert isinstance(r, RetiradaInvalida) and r.motivo is MotivoRetirada.LONGE_DEMAIS


def test_loja_sem_horarios_aceita_a_data_e_avisa_que_o_vendedor_confirma() -> None:
    r = retirada(datetime(2026, 11, 22, 22, 0), SEM_HORARIOS)  # ate domingo a noite
    assert r == RetiradaValida(datetime(2026, 11, 22, 22, 0), horario_a_confirmar=True)


def test_loja_sem_horarios_ainda_recusa_passado_e_data_longe() -> None:
    r = retirada(datetime(2026, 11, 20, 8, 0), SEM_HORARIOS)
    assert isinstance(r, RetiradaInvalida) and r.motivo is MotivoRetirada.PASSADO
    assert r.sugestoes == ()
    r = retirada(datetime(2027, 3, 1, 10, 0), SEM_HORARIOS)
    assert isinstance(r, RetiradaInvalida) and r.motivo is MotivoRetirada.LONGE_DEMAIS


def test_sugestoes_hoje_respeitam_a_antecedencia() -> None:
    agora = datetime(2026, 11, 20, 17, 40)  # sexta, 20 min antes de fechar
    r = validar_retirada(datetime(2026, 11, 20, 17, 50), HORARIOS, agora, antecedencia_min=30)
    assert isinstance(r, RetiradaInvalida) and r.motivo is MotivoRetirada.MUITO_CEDO
    assert all(s.date() > agora.date() for s in r.sugestoes)  # hoje ja nao da


@settings(deadline=None, suppress_health_check=[HealthCheck.too_slow], max_examples=150)
@given(
    quando=st.datetimes(
        min_value=datetime(2026, 11, 1), max_value=datetime(2027, 3, 1), timezones=st.none()
    ),
    agora=st.datetimes(
        min_value=datetime(2026, 11, 10), max_value=datetime(2026, 12, 20), timezones=st.none()
    ),
    max_dias=st.integers(min_value=1, max_value=45),
    cadastrado=st.booleans(),
)
def test_sugestoes_sempre_sao_validas_e_no_maximo_tres(
    quando: datetime, agora: datetime, max_dias: int, cadastrado: bool
) -> None:
    horarios = HORARIOS if cadastrado else SEM_HORARIOS
    r = validar_retirada(quando, horarios, agora, antecedencia_min=30, max_dias=max_dias)
    if isinstance(r, RetiradaValida):
        return
    assert len(r.sugestoes) <= 3
    assert list(r.sugestoes) == sorted(set(r.sugestoes))
    for s in r.sugestoes:
        ok = validar_retirada(s, horarios, agora, antecedencia_min=30, max_dias=max_dias)
        assert isinstance(ok, RetiradaValida), (s, ok)
        faixa = horarios.faixa_do_dia(s.date())
        assert faixa is not None and faixa.abre <= s.time() < faixa.fecha


# --- entrega por motoboy --------------------------------------------------------------------


def entrega(dia: date, periodo: Periodo, *, motoboy: bool = True, **kw: int):  # type: ignore[no-untyped-def]
    return validar_entrega(
        dia, periodo, HORARIOS, AGORA, aceita_motoboy=motoboy, antecedencia_min=30, **kw
    )


def test_so_existe_se_a_loja_entrega() -> None:
    r = entrega(date(2026, 11, 21), Periodo.MANHA, motoboy=False)
    assert isinstance(r, PeriodoInvalido) and r.motivo is MotivoPeriodo.SEM_MOTOBOY
    assert r.sugestoes == ()


def test_dia_e_periodo_sem_horario_exato() -> None:
    r = entrega(date(2026, 11, 21), Periodo.MANHA)
    assert r == PeriodoValido(date(2026, 11, 21), Periodo.MANHA)


def test_periodo_precisa_cruzar_o_funcionamento_da_loja() -> None:
    sabado = date(2026, 11, 21)  # 9h-14h
    assert isinstance(entrega(sabado, Periodo.TARDE), PeriodoValido)  # 12h-14h
    r = entrega(sabado, Periodo.NOITE)
    assert isinstance(r, PeriodoInvalido) and r.motivo is MotivoPeriodo.FORA_DO_HORARIO
    assert (sabado, Periodo.TARDE) in r.sugestoes  # o periodo aberto mais proximo


def test_domingo_fechado_oferece_outros_dias_no_mesmo_periodo() -> None:
    r = entrega(date(2026, 11, 22), Periodo.TARDE)
    assert isinstance(r, PeriodoInvalido) and r.motivo is MotivoPeriodo.LOJA_FECHADA
    assert (date(2026, 11, 23), Periodo.TARDE) in r.sugestoes
    assert all(d.weekday() != 6 for d, _ in r.sugestoes)


def test_entrega_no_passado_ou_no_periodo_que_ja_acabou() -> None:
    r = entrega(date(2026, 11, 19), Periodo.TARDE)
    assert isinstance(r, PeriodoInvalido) and r.motivo is MotivoPeriodo.PASSADO
    manha_de_hoje = entrega(date(2026, 11, 20), Periodo.MANHA)  # agora 10h: ainda ate 12h
    assert isinstance(manha_de_hoje, PeriodoValido)
    agora_tarde = datetime(2026, 11, 20, 17, 45)
    r = validar_entrega(
        date(2026, 11, 20), Periodo.TARDE, HORARIOS, agora_tarde, aceita_motoboy=True
    )
    assert isinstance(r, PeriodoInvalido)  # a loja fecha as 18h: nao da mais tempo


def test_entrega_alem_do_limite() -> None:
    r = entrega(date(2027, 1, 20), Periodo.TARDE)
    assert isinstance(r, PeriodoInvalido) and r.motivo is MotivoPeriodo.LONGE_DEMAIS


def test_entrega_com_loja_sem_horarios_aceita_o_dia_e_o_periodo() -> None:
    r = validar_entrega(date(2026, 11, 22), Periodo.NOITE, SEM_HORARIOS, AGORA, aceita_motoboy=True)
    assert r == PeriodoValido(date(2026, 11, 22), Periodo.NOITE, horario_a_confirmar=True)


@settings(deadline=None, suppress_health_check=[HealthCheck.too_slow], max_examples=150)
@given(
    dia=st.dates(min_value=date(2026, 11, 1), max_value=date(2027, 2, 1)),
    periodo=st.sampled_from(list(Periodo)),
    agora=st.datetimes(
        min_value=datetime(2026, 11, 10), max_value=datetime(2026, 12, 20), timezones=st.none()
    ),
    cadastrado=st.booleans(),
)
def test_sugestoes_de_entrega_sempre_sao_validas(
    dia: date, periodo: Periodo, agora: datetime, cadastrado: bool
) -> None:
    horarios = HORARIOS if cadastrado else SEM_HORARIOS
    r = validar_entrega(dia, periodo, horarios, agora, aceita_motoboy=True)
    if isinstance(r, PeriodoValido):
        return
    assert len(r.sugestoes) <= 3
    for d, p in r.sugestoes:
        ok = validar_entrega(d, p, horarios, agora, aceita_motoboy=True)
        assert isinstance(ok, PeriodoValido), (d, p, ok)


@pytest.mark.parametrize(
    ("hora", "esperado"),
    [
        (time(6, 0), Periodo.MANHA),
        (time(11, 59), Periodo.MANHA),
        (time(12, 0), Periodo.TARDE),
        (time(17, 59), Periodo.TARDE),
        (time(18, 0), Periodo.NOITE),
        (time(22, 30), Periodo.NOITE),
    ],
)
def test_periodo_da_hora(hora: time, esperado: Periodo) -> None:
    assert periodo_da_hora(hora) is esperado


# --- pergunta pronta da retirada (M20) --------------------------------------------------------

HOJE_DATA = AGORA.date()  # sexta
GENERICA = "Qual dia e horário fica bom para você retirar na loja?"


def test_pergunta_da_retirada_hoje_so_o_horario() -> None:
    texto = pergunta_da_retirada(HOJE_DATA, AGORA, HORARIOS)
    assert texto == (
        "Que horas fica melhor para você retirar hoje na loja? Ela abre das 9h às 18h."
    )
    assert texto.count("?") == 1


def test_pergunta_da_retirada_com_tratamento() -> None:
    senhor = pergunta_da_retirada(HOJE_DATA, AGORA, HORARIOS, "o senhor")
    assert senhor.startswith("Que horas fica melhor para o senhor retirar hoje na loja?")
    senhora = pergunta_da_retirada(HOJE_DATA, AGORA, HORARIOS, "a senhora")
    assert "para a senhora retirar" in senhora
    assert "para você retirar" in pergunta_da_retirada(HOJE_DATA, AGORA, HORARIOS, "Sr. Ricardo")
    assert "para o senhor" in pergunta_da_retirada(HOJE_DATA, AGORA, HORARIOS, "Senhor")


@pytest.mark.parametrize(
    ("data", "esperado"),
    [
        (date(2026, 11, 21), "retirar amanhã na loja? Ela abre das 9h às 14h."),
        (date(2026, 11, 23), "retirar no dia 23/11 na loja? Ela abre das 9h às 18h."),
        (date(2026, 12, 10), "retirar no dia 10/12 na loja? Ela abre das 9h às 18h."),
    ],
)
def test_pergunta_da_retirada_quando(data: date, esperado: str) -> None:
    assert esperado in pergunta_da_retirada(data, AGORA, HORARIOS)


def test_pergunta_da_retirada_horario_com_minutos() -> None:
    horarios = HorarioFuncionamento.de_mapa({"sex": "08:30-18:30"})
    texto = pergunta_da_retirada(HOJE_DATA, AGORA, horarios)
    assert texto.endswith("Ela abre das 8h30 às 18h30.")


@pytest.mark.parametrize(
    ("data", "agora", "horarios"),
    [
        (None, AGORA, HORARIOS),  # sem data
        (date(2026, 11, 22), AGORA, HORARIOS),  # domingo: a loja fecha
        (HOJE_DATA, datetime(2026, 11, 20, 18, 0), HORARIOS),  # hoje, depois do fechamento
        (HOJE_DATA, datetime(2026, 11, 20, 21, 30), HORARIOS),
        (date(2026, 11, 19), AGORA, HORARIOS),  # data passada
        (HOJE_DATA, AGORA, SEM_HORARIOS),  # loja sem horario cadastrado
    ],
)
def test_pergunta_da_retirada_generica(
    data: date | None, agora: datetime, horarios: HorarioFuncionamento
) -> None:
    assert pergunta_da_retirada(data, agora, horarios) == GENERICA


def test_pergunta_da_retirada_generica_com_tratamento() -> None:
    assert pergunta_da_retirada(None, AGORA, HORARIOS, "o senhor") == (
        "Qual dia e horário fica bom para o senhor retirar na loja?"
    )
