"""`scripts/backup_retencao.py`: le nomes no stdin e imprime os que devem ser apagados."""

from __future__ import annotations

import subprocess
import sys
from datetime import date, timedelta

from tests.unit.scripts.carregar import BACKEND

SCRIPT = BACKEND / "scripts" / "backup_retencao.py"


def _rodar(tipo: str, hoje: str, entrada: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), "--tipo", tipo, "--hoje", hoje],
        input=entrada,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def _nomes_banco(hoje: date, dias: int) -> list[str]:
    return [f"{hoje - timedelta(days=i)}.dump" for i in range(dias)]


def test_banco_200_dias_apaga_183() -> None:
    hoje = date(2026, 12, 11)
    nomes = _nomes_banco(hoje, 200)
    r = _rodar("banco", str(hoje), "\n".join(nomes) + "\n")
    assert r.returncode == 0, r.stderr
    saida = r.stdout.splitlines()
    assert len(saida) == 183
    assert set(saida) <= set(nomes)
    assert f"{hoje}.dump" not in saida


def test_banco_ignora_parcial_e_lixo() -> None:
    hoje = date(2026, 12, 11)
    entrada = "\n".join(
        [
            "2026-12-11.dump.parcial",
            "2026-12-10.dump",
            "lixo.txt",
            "2026-13-45.dump",
            "2026-12-09.dump.bak",
            "banco/2026-12-08.dump",
            "",
            "   ",
            "2026-12-11.dump",
        ]
    )
    r = _rodar("banco", str(hoje), entrada)
    assert r.returncode == 0
    assert r.stdout == ""  # 2 copias validas, nada sai; parcial e lixo nunca sao listados


def test_banco_so_lixo_ou_vazio() -> None:
    assert _rodar("banco", "2026-12-11", "").stdout == ""
    assert _rodar("banco", "2026-12-11", "x\ny\n").stdout == ""


def test_midias_removidas_mais_antigas_que_seis_meses() -> None:
    entrada = "2026-05-01/\n2026-06-10/\n2026-06-11/\n2026-12-01/\nlixo/\n2026-12-02.dump\n"
    r = _rodar("midias-removidas", "2026-12-11", entrada)
    assert r.returncode == 0
    assert r.stdout.splitlines() == ["2026-05-01/", "2026-06-10/"]


def test_hoje_invalido_ou_tipo_invalido_sai_com_2() -> None:
    assert _rodar("banco", "ontem", "").returncode == 2
    r = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), "--tipo", "x", "--hoje", "2026-12-11"],
        input="",
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert r.returncode == 2
