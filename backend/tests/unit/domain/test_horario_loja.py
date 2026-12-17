"""Horario da loja em grade (spec 053): validacao, mapa canonico, conversao do texto antigo."""

from datetime import time

import pytest

from app.domain.horario_loja import (
    GradeLoja,
    HorarioLojaInvalido,
    converter_texto_livre,
    texto_do_horario,
)
from app.domain.retirada import FaixaHorario, HorarioFuncionamento


def _f(a: str, b: str) -> FaixaHorario:
    ha, ma = a.split(":")
    hb, mb = b.split(":")
    return FaixaHorario(time(int(ha), int(ma)), time(int(hb), int(mb)))


SEMANA = (_f("09:00", "18:00"),) * 5 + (_f("09:00", "13:00"), None)


def _grade(**kw: object) -> GradeLoja:
    return GradeLoja(SEMANA, **kw)  # type: ignore[arg-type]


# --- validacao --------------------------------------------------------------------------------


def test_grade_valida_e_mapa_canonico() -> None:
    g = _grade()
    assert g.para_mapa() == {
        "seg": "09:00-18:00",
        "ter": "09:00-18:00",
        "qua": "09:00-18:00",
        "qui": "09:00-18:00",
        "sex": "09:00-18:00",
        "sab": "09:00-13:00",
    }
    # e o que a retirada e a IA ja entendem
    h = HorarioFuncionamento.de_mapa(g.para_mapa())
    assert h.faixas == g.dias


def test_exige_sete_dias() -> None:
    with pytest.raises(HorarioLojaInvalido) as e:
        GradeLoja(SEMANA[:6])
    assert e.value.campo == "dias"


def test_exige_ao_menos_um_dia_aberto() -> None:
    with pytest.raises(HorarioLojaInvalido) as e:
        GradeLoja((None,) * 7)
    assert e.value.campo == "dias"


@pytest.mark.parametrize(("abre", "fecha"), [("18:00", "09:00"), ("09:00", "09:00")])
def test_fecha_depois_de_abrir(abre: str, fecha: str) -> None:
    ha, hf = (int(abre[:2]), int(fecha[:2]))
    dias = list(SEMANA)
    dias[3] = FaixaHorario(time(ha), time(hf))
    with pytest.raises(HorarioLojaInvalido) as e:
        GradeLoja(tuple(dias))
    assert e.value.campo == "dias[3].fim"


def test_observacao_ate_200_caracteres() -> None:
    _grade(observacao="x" * 200)
    _grade(observacao=" " + "x" * 200 + " ")  # as pontas nao contam
    with pytest.raises(HorarioLojaInvalido) as e:
        _grade(observacao="x" * 201)
    assert e.value.campo == "observacao"


# --- de_mapa ----------------------------------------------------------------------------------


def test_de_mapa_canonico() -> None:
    g = GradeLoja.de_mapa({"seg": "09:00-18:00", "sab": "09:00-13:00"}, "Feriados: fechado")
    assert g is not None
    assert g.dias == (_f("09:00", "18:00"),) + (None,) * 4 + (_f("09:00", "13:00"), None)
    assert g.observacao == "Feriados: fechado"


@pytest.mark.parametrize(
    "mapa",
    [
        {},
        {"Segunda a sexta": "9h às 19h"},
        {"seg": "9h às 19h"},
        {"seg": "09:00-18:00", "Sábado": "09:00-13:00"},  # uma chave fora do padrao
        {"seg": "18:00-09:00"},
        {"seg": "25:00-26:00"},
    ],
)
def test_de_mapa_fora_do_canonico_e_none(mapa: dict[str, str]) -> None:
    assert GradeLoja.de_mapa(mapa) is None


# --- converter o texto livre ------------------------------------------------------------------


def test_converte_o_exemplo_real_com_feriado() -> None:
    g = converter_texto_livre(
        {"Segunda a sexta": "9h às 19h", "Sábado": "9h às 17h", "Domingo e feriados": "Fechado"}
    )
    assert g is not None
    assert g.dias == (_f("09:00", "19:00"),) * 5 + (_f("09:00", "17:00"), None)
    assert g.observacao == "Feriados: fechado"


def test_feriado_com_horario_vira_observacao() -> None:
    g = converter_texto_livre({"Seg a Sex": "9:30 às 18h", "Feriados": "9h às 13h"})
    assert g is not None
    assert g.dias == (_f("09:30", "18:00"),) * 5 + (None, None)
    assert g.observacao == "Feriados: 9h às 13h"


@pytest.mark.parametrize(
    ("mapa", "esperado"),
    [
        ({"Todos os dias": "9h-18h"}, (_f("09:00", "18:00"),) * 7),
        ({"seg-sex": "09:00 - 18:00"}, (_f("09:00", "18:00"),) * 5 + (None, None)),
        ({"Segunda a sábado": "9h às 18h"}, (_f("09:00", "18:00"),) * 6 + (None,)),
        (
            {"Segunda": "9h às 18h", "Domingo": "10h às 14h"},
            (_f("09:00", "18:00"),) + (None,) * 5 + (_f("10:00", "14:00"),),
        ),
        (
            {"Segunda a sexta": "9h às 18h", "Sábado": "fechado", "Domingo": "Fechado"},
            (_f("09:00", "18:00"),) * 5 + (None, None),
        ),
    ],
)
def test_converte_variacoes(
    mapa: dict[str, str], esperado: tuple[FaixaHorario | None, ...]
) -> None:
    g = converter_texto_livre(mapa)
    assert g is not None and g.dias == esperado
    assert g.observacao == ""


def test_ja_canonico_vira_a_grade_equivalente() -> None:
    mapa = _grade().para_mapa()
    g = converter_texto_livre(mapa)
    assert g is not None and g.dias == SEMANA


@pytest.mark.parametrize(
    "mapa",
    [
        {},
        {"Seg a sáb comercial": "9h às 18h"},
        {"Segunda a sexta": "comercial"},
        {"Segunda a sexta": "9h às 18h", "Sábado": "a combinar"},
        {"Segunda a sexta": "9h às 18h", "Sábado": "8h às 12h e 14h às 18h"},
        {"Segunda a sexta": "9h às 18h", "Sexta": "9h às 17h"},  # dia repetido: ambiguo
        {"Segunda": "18h às 9h"},
        {"Segunda": "Fechado"},  # nenhum dia aberto
        {"Feriados": "Fechado"},  # so feriado
    ],
)
def test_ilegivel_nao_converte(mapa: dict[str, str]) -> None:
    assert converter_texto_livre(mapa) is None


# --- texto para o cliente ---------------------------------------------------------------------


def test_texto_do_canonico() -> None:
    mapa = {
        "seg": "09:00-18:00",
        "ter": "09:00-18:00",
        "qua": "09:00-18:00",
        "qui": "09:00-18:00",
        "sex": "09:00-18:00",
        "sab": "09:00-13:00",
    }
    assert texto_do_horario(mapa, "Feriados: fechado") == (
        "Segunda a sexta, das 9h às 18h; sábado, das 9h às 13h; domingo fechado. Feriados: fechado"
    )


def test_texto_do_canonico_sem_observacao_e_com_meia_hora() -> None:
    texto = texto_do_horario({"seg": "09:30-18:00", "dom": "10:00-14:00"})
    assert texto == ("Segunda, das 9h30 às 18h; terça a sábado fechado; domingo, das 10h às 14h")


def test_texto_nao_canonico_sai_como_foi_escrito() -> None:
    mapa = {"Segunda a sexta": "9h às 19h", "Sábado": "9h às 17h"}
    assert texto_do_horario(mapa) == "Segunda a sexta: 9h às 19h; Sábado: 9h às 17h"
    assert texto_do_horario(mapa, "Feriados: fechado") == (
        "Segunda a sexta: 9h às 19h; Sábado: 9h às 17h. Feriados: fechado"
    )


def test_texto_vazio() -> None:
    assert texto_do_horario({}) == ""
    assert texto_do_horario({}, "Feriados: fechado") == "Feriados: fechado"
