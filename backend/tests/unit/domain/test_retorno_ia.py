"""Retorno da IA depois do transbordo: quando volta e o que diz (relogio fixo)."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from app.domain.retirada import HorarioFuncionamento
from app.domain.retorno_ia import (
    JANELA_MARGEM_MIN,
    PRAZO_MAX,
    PRAZO_MIN,
    PRAZO_PADRAO_MIN,
    SituacaoEspera,
    deve_retornar,
    frase_retorno,
)

AGORA = datetime(2026, 12, 4, 10, 0)  # sexta
HORARIOS = HorarioFuncionamento.de_mapa(
    {d: "09:00-18:00" for d in ("seg", "ter", "qua", "qui", "sex", "sab")}
)


def situacao(
    *,
    dono_vendedor: bool = True,
    vendedor_falou: bool = False,
    espera_ha_min: int | None = 5,
    prazo_min: int | None = 5,
) -> SituacaoEspera:
    return SituacaoEspera(
        dono_vendedor=dono_vendedor,
        vendedor_falou_desde_transferencia=vendedor_falou,
        primeira_espera_em=None
        if espera_ha_min is None
        else AGORA - timedelta(minutes=espera_ha_min),
        prazo_min=prazo_min,
    )


def test_constantes_do_prazo() -> None:
    assert (PRAZO_PADRAO_MIN, PRAZO_MIN, PRAZO_MAX) == (5, 2, 60)


def test_volta_apos_prazo() -> None:
    assert deve_retornar(situacao(espera_ha_min=5), AGORA) is True
    assert deve_retornar(situacao(espera_ha_min=30), AGORA) is True


def test_nao_volta_antes_do_prazo() -> None:
    assert deve_retornar(situacao(espera_ha_min=4), AGORA) is False


def test_vendedor_vez_de_falar_nao_volta() -> None:
    assert deve_retornar(situacao(vendedor_falou=True, espera_ha_min=60), AGORA) is False


def test_prazo_none_nunca_volta() -> None:
    assert deve_retornar(situacao(prazo_min=None, espera_ha_min=600), AGORA) is False


def test_sem_espera_nao_volta() -> None:
    assert deve_retornar(situacao(espera_ha_min=None), AGORA) is False


def test_dono_ia_nao_volta() -> None:
    assert deve_retornar(situacao(dono_vendedor=False, espera_ha_min=60), AGORA) is False


def test_frase_dentro_do_horario() -> None:
    assert frase_retorno(HORARIOS, AGORA) == (
        "O vendedor está ocupado agora; enquanto isso eu sigo com você."
    )


@pytest.mark.parametrize(
    ("agora", "esperado"),
    [
        (
            datetime(2026, 12, 4, 22, 0),  # sexta 22h -> sabado
            "O vendedor te responde quando a loja abrir, amanhã às 9h; "
            "enquanto isso eu sigo com você.",
        ),
        (
            datetime(2026, 12, 5, 22, 0),  # sabado 22h, domingo fechado -> segunda
            "O vendedor te responde quando a loja abrir, na segunda às 9h; "
            "enquanto isso eu sigo com você.",
        ),
        (
            datetime(2026, 12, 4, 6, 0),  # sexta antes de abrir
            "O vendedor te responde quando a loja abrir, hoje às 9h; "
            "enquanto isso eu sigo com você.",
        ),
        (
            datetime(2026, 12, 4, 18, 0),  # fecha as 18h: ja esta fora
            "O vendedor te responde quando a loja abrir, amanhã às 9h; "
            "enquanto isso eu sigo com você.",
        ),
    ],
)
def test_frase_fora_do_horario(agora: datetime, esperado: str) -> None:
    assert frase_retorno(HORARIOS, agora) == esperado


def test_frase_fora_do_horario_amanha_9h() -> None:
    frase = frase_retorno(HORARIOS, datetime(2026, 12, 4, 22, 0))
    assert "amanhã às 9h" in frase


def test_frase_com_minutos() -> None:
    horarios = HorarioFuncionamento.de_mapa({"seg": "09:30-18:00"})
    frase = frase_retorno(horarios, datetime(2026, 12, 4, 22, 0))  # sexta -> segunda
    assert "na segunda às 9h30" in frase


def test_frase_dia_da_semana_com_artigo() -> None:
    horarios = HorarioFuncionamento.de_mapa({"sab": "09:00-13:00"})
    assert "no sábado às 9h" in frase_retorno(horarios, datetime(2026, 12, 2, 22, 0))  # quarta


def test_frase_sem_horario() -> None:
    sem = HorarioFuncionamento.de_mapa({})
    assert frase_retorno(sem, AGORA) == (
        "O vendedor te responde assim que puder; enquanto isso eu sigo com você."
    )


def test_espera_alem_do_prazo_mais_a_margem_nao_volta() -> None:
    """Revisao do PR #225: espera antiga (deploy, cron parado) nao e retomada."""
    agora = datetime(2026, 12, 4, 15, 0)
    s = SituacaoEspera(
        dono_vendedor=True,
        vendedor_falou_desde_transferencia=False,
        primeira_espera_em=agora - timedelta(minutes=5 + JANELA_MARGEM_MIN + 1),
        prazo_min=5,
    )
    assert deve_retornar(s, agora) is False
    s2 = SituacaoEspera(True, False, agora - timedelta(minutes=5 + JANELA_MARGEM_MIN), 5)
    assert deve_retornar(s2, agora) is True
