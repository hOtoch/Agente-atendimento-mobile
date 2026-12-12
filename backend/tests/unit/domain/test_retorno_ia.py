"""Retorno da IA depois do transbordo: quando volta e o que diz (relogio fixo)."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from app.domain.retirada import HorarioFuncionamento
from app.domain.retorno_ia import (
    ESPERA_MAXIMA,
    PRAZO_MAX,
    PRAZO_MIN,
    PRAZO_PADRAO_MIN,
    MotivoRetorno,
    SituacaoEspera,
    decidir_retorno,
    frase_retorno,
)

AGORA = datetime(2026, 12, 4, 10, 0)  # sexta, loja aberta (09:00-18:00)
HORARIOS = HorarioFuncionamento.de_mapa(
    {d: "09:00-18:00" for d in ("seg", "ter", "qua", "qui", "sex", "sab")}
)
SEM_HORARIO = HorarioFuncionamento.de_mapa({})


def situacao(
    *,
    dono_vendedor: bool = True,
    transferido_ha_min: int | None = 5,
    vendedor_falou: bool = False,
    espera_ha_min: int | None = 5,
    cliente_escreveu: bool | None = None,
    prazo_min: int | None = 5,
    apos_fala_vendedor: bool = False,
    cliente_calado: bool = False,
    prazo_calado_min: int = 15,
) -> SituacaoEspera:
    """Por padrao as opcoes A e B vem desligadas (comportamento de antes do M42)."""
    return SituacaoEspera(
        dono_vendedor=dono_vendedor,
        transferido_em=None
        if transferido_ha_min is None
        else AGORA - timedelta(minutes=transferido_ha_min),
        ultima_fala_vendedor_em=AGORA - timedelta(minutes=1) if vendedor_falou else None,
        primeira_espera_em=None
        if espera_ha_min is None
        else AGORA - timedelta(minutes=espera_ha_min),
        cliente_escreveu_desde_transferencia=(
            espera_ha_min is not None if cliente_escreveu is None else cliente_escreveu
        ),
        prazo_min=prazo_min,
        apos_fala_vendedor=apos_fala_vendedor,
        cliente_calado=cliente_calado,
        prazo_calado_min=prazo_calado_min,
    )


def test_constantes() -> None:
    assert (PRAZO_PADRAO_MIN, PRAZO_MIN, PRAZO_MAX) == (5, 2, 60)
    assert ESPERA_MAXIMA == timedelta(hours=12)  # noqa: SIM300


def test_volta_apos_prazo() -> None:
    assert decidir_retorno(situacao(espera_ha_min=5), AGORA, HORARIOS) is MotivoRetorno.ESPERA
    assert decidir_retorno(situacao(espera_ha_min=30), AGORA, HORARIOS) is MotivoRetorno.ESPERA


def test_nao_volta_antes_do_prazo() -> None:
    assert decidir_retorno(situacao(espera_ha_min=4), AGORA, HORARIOS) is None


def test_prazo_none_nunca_volta() -> None:
    assert decidir_retorno(situacao(prazo_min=None, espera_ha_min=600), AGORA, HORARIOS) is None


def test_sem_espera_nao_volta() -> None:
    assert decidir_retorno(situacao(espera_ha_min=None), AGORA, HORARIOS) is None


def test_dono_ia_nao_volta() -> None:
    assert (
        decidir_retorno(
            situacao(dono_vendedor=False, espera_ha_min=60, cliente_calado=True), AGORA, HORARIOS
        )
        is None
    )


@pytest.mark.parametrize(
    ("kw", "esperado"),
    [
        ({"espera_ha_min": 5}, MotivoRetorno.ESPERA),
        ({"espera_ha_min": 4}, None),
        ({"vendedor_falou": True, "espera_ha_min": 60}, None),
        ({"prazo_min": None, "espera_ha_min": 600}, None),
        ({"espera_ha_min": None}, None),
        ({"dono_vendedor": False, "espera_ha_min": 60}, None),
        ({"espera_ha_min": None, "cliente_escreveu": False, "transferido_ha_min": 120}, None),
    ],
)
def test_opcoes_desligadas_igual_a_hoje(kw: dict[str, object], esperado: object) -> None:
    """Com A e B desligadas, so volta quem esperou o prazo sem o vendedor falar."""
    s = situacao(apos_fala_vendedor=False, cliente_calado=False, **kw)  # type: ignore[arg-type]
    assert decidir_retorno(s, AGORA, HORARIOS) == esperado


def test_opcao_a_vendedor_falou_e_cliente_escreveu_depois() -> None:
    s = situacao(vendedor_falou=True, espera_ha_min=10, apos_fala_vendedor=True)
    assert decidir_retorno(s, AGORA, HORARIOS) is MotivoRetorno.ESPERA


def test_opcao_a_respeita_o_prazo() -> None:
    s = situacao(vendedor_falou=True, espera_ha_min=4, apos_fala_vendedor=True)
    assert decidir_retorno(s, AGORA, HORARIOS) is None


def test_opcao_a_desligada_vendedor_falou_nao_volta() -> None:
    s = situacao(vendedor_falou=True, espera_ha_min=60, apos_fala_vendedor=False)
    assert decidir_retorno(s, AGORA, HORARIOS) is None


def test_opcao_a_sem_msg_do_cliente_depois_da_fala_nao_volta_por_espera() -> None:
    s = situacao(
        vendedor_falou=True, espera_ha_min=None, cliente_escreveu=True, apos_fala_vendedor=True
    )
    assert decidir_retorno(s, AGORA, HORARIOS) is None


def test_nunca_desliga_tudo() -> None:
    s = situacao(
        prazo_min=None,
        espera_ha_min=30,
        vendedor_falou=True,
        apos_fala_vendedor=True,
        cliente_calado=True,
    )
    assert decidir_retorno(s, AGORA, HORARIOS) is None
    calado = situacao(
        prazo_min=None,
        espera_ha_min=None,
        cliente_escreveu=False,
        transferido_ha_min=120,
        cliente_calado=True,
    )
    assert decidir_retorno(calado, AGORA, HORARIOS) is None


def test_espera_ate_12h() -> None:
    assert decidir_retorno(situacao(espera_ha_min=12 * 60), AGORA, HORARIOS) is MotivoRetorno.ESPERA
    assert decidir_retorno(situacao(espera_ha_min=3 * 60), AGORA, HORARIOS) is MotivoRetorno.ESPERA
    assert decidir_retorno(situacao(espera_ha_min=12 * 60 + 1), AGORA, HORARIOS) is None


def _calado(**kw: object) -> SituacaoEspera:
    base: dict[str, object] = {
        "espera_ha_min": None,
        "cliente_escreveu": False,
        "transferido_ha_min": 15,
        "cliente_calado": True,
    }
    base.update(kw)
    return situacao(**base)  # type: ignore[arg-type]


def test_opcao_b_cliente_calado_apos_o_prazo() -> None:
    assert decidir_retorno(_calado(), AGORA, HORARIOS) is MotivoRetorno.CALADO
    assert decidir_retorno(_calado(transferido_ha_min=14), AGORA, HORARIOS) is None


def test_opcao_b_usa_o_prazo_proprio() -> None:
    s = _calado(transferido_ha_min=30, prazo_calado_min=45)
    assert decidir_retorno(s, AGORA, HORARIOS) is None
    s = _calado(transferido_ha_min=45, prazo_calado_min=45)
    assert decidir_retorno(s, AGORA, HORARIOS) is MotivoRetorno.CALADO


def test_opcao_b_desligada() -> None:
    assert decidir_retorno(_calado(cliente_calado=False), AGORA, HORARIOS) is None


def test_opcao_b_vendedor_falou_nao_retoma() -> None:
    assert decidir_retorno(_calado(vendedor_falou=True), AGORA, HORARIOS) is None


def test_opcao_b_cliente_escreveu_nao_e_calado() -> None:
    assert decidir_retorno(_calado(cliente_escreveu=True), AGORA, HORARIOS) is None


def test_opcao_b_sem_transferencia_conhecida() -> None:
    assert decidir_retorno(_calado(transferido_ha_min=None), AGORA, HORARIOS) is None


def test_opcao_b_fora_do_horario_espera_abrir() -> None:
    noite = datetime(2026, 12, 4, 22, 0)  # sexta, fechada
    s = SituacaoEspera(
        dono_vendedor=True,
        transferido_em=noite - timedelta(hours=2),
        ultima_fala_vendedor_em=None,
        primeira_espera_em=None,
        cliente_escreveu_desde_transferencia=False,
        prazo_min=5,
        apos_fala_vendedor=True,
        cliente_calado=True,
        prazo_calado_min=15,
    )
    assert decidir_retorno(s, noite, HORARIOS) is None
    # a loja abre as 9h de sabado: 11h depois da transferencia, ainda dentro das 12 h
    abriu = datetime(2026, 12, 5, 9, 0)
    s2 = replace(s, transferido_em=abriu - timedelta(hours=11))
    assert decidir_retorno(s2, abriu, HORARIOS) is MotivoRetorno.CALADO


def test_opcao_b_passou_de_12h() -> None:
    assert decidir_retorno(_calado(transferido_ha_min=12 * 60), AGORA, HORARIOS) is (
        MotivoRetorno.CALADO
    )
    assert decidir_retorno(_calado(transferido_ha_min=12 * 60 + 1), AGORA, HORARIOS) is None


def test_opcao_b_sem_horario_cadastrado_conta_como_aberta() -> None:
    assert decidir_retorno(_calado(), AGORA, SEM_HORARIO) is MotivoRetorno.CALADO


def test_loja_fechada_hoje_sem_faixa_nao_retoma_calado() -> None:
    domingo = datetime(2026, 12, 6, 10, 0)  # domingo, sem faixa
    s = SituacaoEspera(
        dono_vendedor=True,
        transferido_em=domingo - timedelta(minutes=30),
        ultima_fala_vendedor_em=None,
        primeira_espera_em=None,
        cliente_escreveu_desde_transferencia=False,
        prazo_min=5,
        apos_fala_vendedor=True,
        cliente_calado=True,
        prazo_calado_min=15,
    )
    assert decidir_retorno(s, domingo, HORARIOS) is None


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
