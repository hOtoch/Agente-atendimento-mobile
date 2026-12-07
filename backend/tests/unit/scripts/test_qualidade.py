"""`scripts/qualidade.py --analisar`: dia padrao (ontem em Brasilia), --dia e a contagem."""

from __future__ import annotations

import importlib.util
import sys
from datetime import UTC, date, datetime
from types import ModuleType

import pytest

from tests.unit.scripts.carregar import BACKEND


def carregar_qualidade() -> ModuleType:
    if "qualidade_script" in sys.modules:
        return sys.modules["qualidade_script"]
    spec = importlib.util.spec_from_file_location(
        "qualidade_script", BACKEND / "scripts" / "qualidade.py"
    )
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["qualidade_script"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


script = carregar_qualidade()
AGORA = datetime(2026, 12, 7, 2, 30, tzinfo=UTC)  # 23h30 de 06/12 em Brasilia


def test_exige_a_acao_e_valida_a_data() -> None:
    with pytest.raises(SystemExit) as erro:
        script.analisar([])
    assert erro.value.code == 2
    with pytest.raises(SystemExit) as erro:
        script.analisar(["--analisar", "--dia", "ontem"])
    assert erro.value.code == 2


def test_dia_padrao_e_ontem_em_brasilia() -> None:
    args = script.analisar(["--analisar"])
    assert args.dia is None
    assert script.dia_pedido(args, AGORA) == date(2026, 12, 5)
    assert script.dia_pedido(script.analisar(["--analisar", "--dia", "2026-11-30"]), AGORA) == date(
        2026, 11, 30
    )


async def test_analisa_o_dia_e_imprime_quantas_conversas(
    capsys: pytest.CaptureFixture[str],
) -> None:
    pedidos: list[date] = []

    async def analisar(dia: date) -> int:
        pedidos.append(dia)
        return 42

    codigo = await script.rodar(
        script.analisar(["--analisar", "--dia", "2026-12-04"]), analisar, AGORA
    )

    assert codigo == 0
    assert pedidos == [date(2026, 12, 4)]
    saida = capsys.readouterr().out
    assert "42" in saida and "2026-12-04" in saida


async def test_recusa_dia_no_futuro_ou_de_hoje(capsys: pytest.CaptureFixture[str]) -> None:
    async def analisar(dia: date) -> int:
        raise AssertionError("nao deveria analisar")

    for dia in ("2026-12-06", "2026-12-20"):  # hoje em Brasilia (06/12) e futuro
        codigo = await script.rodar(script.analisar(["--analisar", "--dia", dia]), analisar, AGORA)
        assert codigo == 2
    assert "ainda não terminou" in capsys.readouterr().err
