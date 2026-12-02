"""`scripts/precisa_regressao.py`: o deploy so roda o roteiro real quando o agente mudou."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.unit.scripts.carregar import carregar_script

pr = carregar_script("precisa_regressao")


@pytest.mark.parametrize(
    "arquivo",
    [
        "backend/app/application/agente/templates/sistema_base.md",
        "backend/app/application/agente/ferramentas/estoque.py",
        "backend/app/domain/registro.py",
        "backend/app/adapters/outbound/llm/openai.py",
        "backend/app/application/llm.py",
        "backend/evals/roteiro_power/formal.py",
    ],
)
def test_mudanca_no_agente_roda_o_roteiro(arquivo: str) -> None:
    decisao = pr.decidir(["frontend/src/app/page.tsx", arquivo])
    assert decisao.roda
    assert arquivo in decisao.motivo


def test_mudanca_so_fora_do_agente_pula() -> None:
    decisao = pr.decidir(
        [
            "frontend/src/features/inbox/inbox.tsx",
            "backend/app/adapters/inbound/http/webchat.py",
            "infra/prod/deploy.ps1",
            "docs/apps/infra.md",
        ]
    )
    assert not decisao.roda
    assert "4 arquivo" in decisao.motivo


def test_sem_mudanca_pula() -> None:
    assert not pr.decidir([]).roda


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(repo: Path, caminho: str, texto: str) -> str:
    arquivo = repo / caminho
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(texto, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", caminho)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    _commit(tmp_path, "README.md", "x")
    return tmp_path


def test_main_pula_quando_so_o_painel_mudou(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    no_ar = _git(repo, "rev-parse", "HEAD")
    novo = _commit(repo, "frontend/src/app/page.tsx", "painel")
    assert pr.main(["--repo", str(repo), "--de", no_ar[:7], "--para", novo]) == pr.PULAR
    assert "PULAR" in capsys.readouterr().out


def test_main_roda_quando_o_prompt_mudou(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    no_ar = _git(repo, "rev-parse", "HEAD")
    novo = _commit(repo, "backend/app/application/agente/templates/sistema_base.md", "prompt")
    assert pr.main(["--repo", str(repo), "--de", no_ar[:7], "--para", novo]) == pr.RODAR
    assert "sistema_base.md" in capsys.readouterr().out


@pytest.mark.parametrize("de", ["", "legado", "abcdef1"])
def test_main_roda_quando_nao_sabe_o_que_esta_no_ar(
    repo: Path, de: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Sem o commit no ar (primeiro deploy, release legado, fora do repo): roda por seguranca."""
    novo = _commit(repo, "frontend/x.tsx", "y")
    assert pr.main(["--repo", str(repo), "--de", de, "--para", novo]) == pr.RODAR
    assert "RODAR" in capsys.readouterr().out
