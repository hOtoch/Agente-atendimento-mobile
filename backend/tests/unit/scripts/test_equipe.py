"""`scripts/equipe.py`: lista, marca e desmarca a equipe (casos com fakes, sem banco)."""

from __future__ import annotations

import importlib.util
import sys
from types import ModuleType
from uuid import uuid4

import pytest

from app.application.auth.equipe import GerirEquipe
from app.application.auth.memoria import MemoriaUsuarios
from tests.unit.scripts.carregar import BACKEND


def carregar_equipe() -> ModuleType:
    if "equipe_script" in sys.modules:
        return sys.modules["equipe_script"]
    spec = importlib.util.spec_from_file_location(
        "equipe_script", BACKEND / "scripts" / "equipe.py"
    )
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["equipe_script"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


script = carregar_equipe()


@pytest.fixture
def memoria() -> MemoriaUsuarios:
    m = MemoriaUsuarios()
    loja = uuid4()
    m.adicionar_loja(loja, "Loja X")
    m.adicionar(loja, "dono@x.com", "h")
    m.adicionar(loja, "eq@x.com", "h", equipe=True)
    return m


async def _rodar(memoria: MemoriaUsuarios, *argv: str) -> int:
    return await script.rodar(script.analisar(list(argv)), GerirEquipe(memoria))


async def test_listar_mostra_so_a_equipe(
    memoria: MemoriaUsuarios, capsys: pytest.CaptureFixture[str]
) -> None:
    assert await _rodar(memoria, "--listar") == 0
    saida = capsys.readouterr().out
    assert "eq@x.com" in saida and "Loja X" in saida
    assert "dono@x.com" not in saida


async def test_marcar_e_desmarcar(memoria: MemoriaUsuarios) -> None:
    gerir = GerirEquipe(memoria)
    assert await _rodar(memoria, "--marcar", "--email", "Dono@X.com") == 0
    assert {u.email for u in await gerir.listar()} == {"dono@x.com", "eq@x.com"}
    assert await _rodar(memoria, "--desmarcar", "--email", "dono@x.com") == 0
    assert {u.email for u in await gerir.listar()} == {"eq@x.com"}


async def test_email_inexistente_sai_2(
    memoria: MemoriaUsuarios, capsys: pytest.CaptureFixture[str]
) -> None:
    assert await _rodar(memoria, "--marcar", "--email", "ninguem@x.com") == 2
    assert "ninguem@x.com" in capsys.readouterr().err


def test_marcar_exige_email() -> None:
    with pytest.raises(SystemExit) as saida:
        script.analisar(["--marcar"])
    assert saida.value.code == 2
