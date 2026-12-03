"""`infra/prod/deploy.ps1`: regressao do roteiro antes de publicar (teto, pular, bloquear).

Nada aqui publica nada: so le o script e roda o modo seco (`-ModoSeco`), que imprime o plano e sai
antes de qualquer SSH, git ou build. O modo seco precisa do PowerShell (pula se nao houver).

ATENCAO: o script roda a partir de uma COPIA em pasta temporaria, com chave SSH inexistente e
servidor invalido. Assim, mesmo que o `-ModoSeco` falhe em sair cedo, o script morre ao procurar a
chave e NUNCA alcanca a VPS, o git ou o build do repositorio real.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

DEPLOY = Path(__file__).resolve().parents[3] / "infra" / "prod" / "deploy.ps1"
POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")


def _texto() -> str:
    return DEPLOY.read_text(encoding="utf-8")


def test_parametros_da_regressao_existem_e_o_bloqueio_vem_desligado() -> None:
    texto = _texto()
    assert re.search(r"\[decimal\]\$TetoUS\s*=\s*0\.50?\b", texto)
    assert "[switch]$SemRegressao" in texto
    assert "[switch]$RegressaoBloqueia" in texto
    assert "[switch]$ModoSeco" in texto


def test_script_so_tem_ascii_para_o_powershell_5_ler_sem_bom() -> None:
    _texto().encode("ascii")


def test_regressao_roda_o_roteiro_real_com_teto_antes_do_build() -> None:
    texto = _texto()
    assert "evals.roteiro" in texto and "--confirmo-custo" in texto and "--teto-us" in texto
    assert texto.index('Write-Passo "regressao') < texto.index('Write-Passo "build do painel')


def test_sem_regressao_fica_registrado_no_log_do_deploy() -> None:
    texto = _texto()
    assert "deploy.log" in texto
    assert 'Write-LogDeploy "ATENCAO: -SemRegressao' in texto


def test_nada_so_do_windows_e_avaliado_antes_do_modo_seco() -> None:
    """O CI roda o modo seco no `pwsh` do Linux, onde `$env:SystemRoot` nao existe: o caminho do
    `tar.exe` do Windows so pode ser montado depois do `exit 0` do modo seco."""
    texto = _texto()
    antes_do_modo_seco = texto[: texto.index("if ($ModoSeco) {")]
    assert "$env:SystemRoot" not in antes_do_modo_seco


def _rodar_seco(tmp_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    assert POWERSHELL is not None
    copia = tmp_path / "infra" / "prod" / "deploy.ps1"
    copia.parent.mkdir(parents=True)
    shutil.copyfile(DEPLOY, copia)
    return subprocess.run(
        [POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-File", str(copia), "-ModoSeco",
         "-Chave", str(tmp_path / "chave-que-nao-existe"), "-Servidor", "root@servidor.invalido",
         *args],
        capture_output=True,
        text=True,
        timeout=60,
        stdin=subprocess.DEVNULL,
        check=False,
    )  # fmt: skip


@pytest.mark.skipif(POWERSHELL is None, reason="PowerShell indisponivel")
def test_modo_seco_mostra_o_plano_padrao_sem_bloquear(tmp_path: Path) -> None:
    r = _rodar_seco(tmp_path)
    assert r.returncode == 0, r.stderr
    saida = r.stdout
    assert "evals.roteiro --modo real" in saida
    assert re.search(r"--teto-us 0\.5", saida)
    assert "--confirmo-custo" in saida
    assert "RegressaoBloqueia: desligado" in saida
    assert "SemRegressao: nao" in saida


@pytest.mark.skipif(POWERSHELL is None, reason="PowerShell indisponivel")
def test_modo_seco_com_teto_e_bloqueio(tmp_path: Path) -> None:
    r = _rodar_seco(tmp_path, "-TetoUS", "0.25", "-RegressaoBloqueia")
    assert r.returncode == 0, r.stderr
    assert re.search(r"--teto-us 0\.25", r.stdout)
    assert "RegressaoBloqueia: ligado" in r.stdout


@pytest.mark.skipif(POWERSHELL is None, reason="PowerShell indisponivel")
def test_modo_seco_sem_regressao_nao_roda_o_roteiro(tmp_path: Path) -> None:
    r = _rodar_seco(tmp_path, "-SemRegressao")
    assert r.returncode == 0, r.stderr
    assert "SemRegressao: sim" in r.stdout
    assert "PULADA" in r.stdout
    assert "evals.roteiro --modo real" not in r.stdout


def test_env_file_vai_relativo_para_o_uv_nao_quebrar_o_caminho_no_espaco() -> None:
    """O `uv` le o `--env-file` como uma linha de shell: contrabarra vira escape e o espaco separa
    ("D:\\Otoch IA Solutions\\PS Power\\.env" vira `Power.env`, "..\\..\\.env" vira "....env").
    O roteiro roda em `.worktrees/deploy/backend` e recebe o `.env` da raiz pelo caminho relativo
    com barra normal. O absoluto nunca vai para o `--env-file`."""
    texto = _texto()
    assert "$EnvRegressao = '../../../.env'" in texto
    assert "Get-ArgumentosRegressao (Join-Path $Raiz '.env')" not in texto


@pytest.mark.skipif(POWERSHELL is None, reason="PowerShell indisponivel")
def test_modo_seco_mostra_o_env_file_relativo(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("X=1\n", encoding="ascii")
    r = _rodar_seco(tmp_path)
    assert r.returncode == 0, r.stderr
    assert "--env-file ../../../.env" in r.stdout
    assert str(tmp_path) not in r.stdout


def test_regressao_so_roda_quando_o_agente_mudou() -> None:
    """O roteiro real (pago) so roda se `scripts/precisa_regressao.py` disser que o agente mudou
    entre o commit no ar (link /opt/atendimento/app) e o novo; -ForcarRegressao roda sempre."""
    texto = _texto()
    assert "[switch]$ForcarRegressao" in texto
    assert "readlink -f /opt/atendimento/app" in texto
    assert "scripts/precisa_regressao.py" in texto
    assert '"--de=$NoAr"' in texto  # PowerShell 5.1 descarta argumento vazio: vai no formato --de=
    assert 'Write-LogDeploy "regressao PULADA' in texto
    decisao = texto.index("scripts/precisa_regressao.py", texto.index("if ($ModoSeco) {"))
    decisao = texto.index("scripts/precisa_regressao.py", decisao + 1)
    assert decisao < texto.index("Get-ArgumentosRegressao $SaidaRegressao")


@pytest.mark.skipif(POWERSHELL is None, reason="PowerShell indisponivel")
def test_modo_seco_explica_quando_a_regressao_roda(tmp_path: Path) -> None:
    r = _rodar_seco(tmp_path)
    assert r.returncode == 0, r.stderr
    assert "ForcarRegressao: nao" in r.stdout
    assert "precisa_regressao.py" in r.stdout


@pytest.mark.skipif(POWERSHELL is None, reason="PowerShell indisponivel")
def test_modo_seco_com_forcar_regressao(tmp_path: Path) -> None:
    r = _rodar_seco(tmp_path, "-ForcarRegressao")
    assert r.returncode == 0, r.stderr
    assert "ForcarRegressao: sim" in r.stdout
