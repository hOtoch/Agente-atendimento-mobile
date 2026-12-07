"""`scripts/admin.py`: cria, lista, desativa e reativa admins (casos com fakes, sem banco)."""

from __future__ import annotations

import importlib.util
import sys
from types import ModuleType
from uuid import uuid4

import pytest

from app.application.auth.admin import GerirAdmins
from app.application.auth.memoria import MemoriaSessoes, MemoriaUsuarios, SenhaSemHash
from tests.unit.scripts.carregar import BACKEND


def carregar_admin() -> ModuleType:
    if "admin_script" in sys.modules:
        return sys.modules["admin_script"]
    spec = importlib.util.spec_from_file_location("admin_script", BACKEND / "scripts" / "admin.py")
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["admin_script"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


script = carregar_admin()


@pytest.fixture
def memoria() -> MemoriaUsuarios:
    m = MemoriaUsuarios()
    loja = uuid4()
    m.adicionar_loja(loja, "Loja X")
    m.adicionar(loja, "dono@x.com", "h")
    return m


async def _rodar(memoria: MemoriaUsuarios, *argv: str) -> int:
    casos = GerirAdmins(memoria, SenhaSemHash(), MemoriaSessoes())
    return await script.rodar(script.analisar(list(argv)), casos)


async def test_criar_imprime_a_senha_provisoria_uma_vez(
    memoria: MemoriaUsuarios, capsys: pytest.CaptureFixture[str]
) -> None:
    assert await _rodar(memoria, "--criar", "--email", "Adm@X.com") == 0
    saida = capsys.readouterr().out
    admin = await memoria.obter_por_email("adm@x.com")
    assert admin is not None and admin.admin is True and admin.loja_id is None
    senha = admin.senha_hash.removeprefix("hash:")
    assert saida.count(senha) == 1 and "adm@x.com" in saida


async def test_criar_com_email_existente_sai_2(
    memoria: MemoriaUsuarios, capsys: pytest.CaptureFixture[str]
) -> None:
    assert await _rodar(memoria, "--criar", "--email", "dono@x.com") == 2
    assert "dono@x.com" in capsys.readouterr().err
    assert await memoria.listar_admins() == []


async def test_listar_mostra_so_admins(
    memoria: MemoriaUsuarios, capsys: pytest.CaptureFixture[str]
) -> None:
    await _rodar(memoria, "--criar", "--email", "adm@x.com")
    capsys.readouterr()
    assert await _rodar(memoria, "--listar") == 0
    saida = capsys.readouterr().out
    assert "adm@x.com" in saida and "dono@x.com" not in saida


async def test_listar_vazio(memoria: MemoriaUsuarios, capsys: pytest.CaptureFixture[str]) -> None:
    assert await _rodar(memoria, "--listar") == 0
    assert "Nenhum admin" in capsys.readouterr().out


async def test_desativar_e_reativar(memoria: MemoriaUsuarios) -> None:
    await _rodar(memoria, "--criar", "--email", "adm@x.com")
    assert await _rodar(memoria, "--desativar", "--email", "adm@x.com") == 0
    admin = await memoria.obter_por_email("adm@x.com")
    assert admin is not None and admin.ativo is False
    assert await _rodar(memoria, "--reativar", "--email", "adm@x.com") == 0
    admin = await memoria.obter_por_email("adm@x.com")
    assert admin is not None and admin.ativo is True


async def test_login_de_loja_e_email_inexistente_sai_2(
    memoria: MemoriaUsuarios, capsys: pytest.CaptureFixture[str]
) -> None:
    for acao in ("--desativar", "--reativar"):
        assert await _rodar(memoria, acao, "--email", "dono@x.com") == 2
        assert await _rodar(memoria, acao, "--email", "ninguem@x.com") == 2
    assert "ninguem@x.com" in capsys.readouterr().err


def test_acoes_exigem_email() -> None:
    for acao in ("--criar", "--desativar", "--reativar"):
        with pytest.raises(SystemExit) as saida:
            script.analisar([acao])
        assert saida.value.code == 2
