"""`infra/prod/receber-deploy.sh`: receptor SSH do deploy (comando forcado da chave do CD).

Roda o script com `bash`, sem root: `RECEPTOR_BASE` aponta para uma pasta temporaria e o
`deploy-remoto.sh` do pacote e um falso que so registra os argumentos. Nada toca a VPS.
"""

from __future__ import annotations

import io
import os
import re
import subprocess
import tarfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[3]
RECEPTOR = RAIZ / "infra" / "prod" / "receber-deploy.sh"
DEPLOY_REMOTO = RAIZ / "infra" / "prod" / "deploy-remoto.sh"

SHA = "0123456789abcdef0123456789abcdef01234567"
DOMINIO = "atendimento.exemplo.com.br"


def _rodar(
    base: Path, pedido: str | None, entrada: bytes = b""
) -> subprocess.CompletedProcess[bytes]:
    env = {"PATH": os.environ["PATH"], "RECEPTOR_BASE": str(base)}
    if pedido is not None:
        env["SSH_ORIGINAL_COMMAND"] = pedido
    return subprocess.run(
        ["bash", str(RECEPTOR)],
        input=entrada,
        capture_output=True,
        env=env,
        timeout=30,
        check=False,
    )


def _adicionar(tar: tarfile.TarFile, nome: str, dados: bytes, modo: int = 0o644) -> None:
    info = tarfile.TarInfo(nome)
    info.size = len(dados)
    info.mode = modo
    tar.addfile(info, io.BytesIO(dados))


def _targz(arquivos: dict[str, tuple[bytes, int]]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for nome, (dados, modo) in arquivos.items():
            _adicionar(tar, nome, dados, modo)
    return buf.getvalue()


def _pacote(codigo_saida: int = 0) -> bytes:
    falso = (
        "#!/usr/bin/env bash\n"
        'printf "%s\\n" "$@" > "$RECEPTOR_BASE/chamada.txt"\n'
        f"echo saida-do-falso\nexit {codigo_saida}\n"
    )
    app = _targz(
        {
            "infra/prod/deploy-remoto.sh": (falso.encode(), 0o755),
            "backend/app.txt": (b"app", 0o644),
        }
    )
    nxt = _targz({".next/BUILD_ID": (b"build", 0o644)})
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        _adicionar(tar, "app.tar.gz", app)
        _adicionar(tar, "next.tar.gz", nxt)
    return buf.getvalue()


# --- pedidos desconhecidos -------------------------------------------------------------


@pytest.mark.parametrize(
    "pedido",
    [
        None,
        "",
        "bash",
        "versao; rm -rf /",
        "versao && id",
        "versao extra",
        "versao\nrm -rf /",
        "rm -rf /",
        "implantar",
        f"implantar {SHA}",
        f"implantar {SHA} {DOMINIO} extra",
        f"implantar {SHA}; id {DOMINIO}",
    ],
)
def test_comando_desconhecido_recusa(tmp_path: Path, pedido: str | None) -> None:
    r = _rodar(tmp_path, pedido, _pacote())
    assert r.returncode != 0
    assert r.stdout == b""
    assert not (tmp_path / "releases").exists()


@pytest.mark.parametrize("sha", ["abc", SHA.upper(), SHA[:-1], SHA + "0", "g" * 40, "$(id)"])
def test_sha_invalido_recusa_antes_de_ler_o_stdin(tmp_path: Path, sha: str) -> None:
    leitura, escrita = os.pipe()
    os.write(escrita, b"intacto")
    try:
        env = {
            "PATH": os.environ["PATH"],
            "RECEPTOR_BASE": str(tmp_path),
            "SSH_ORIGINAL_COMMAND": f"implantar {sha} {DOMINIO}",
        }
        r = subprocess.run(
            ["bash", str(RECEPTOR)],
            stdin=leitura,
            capture_output=True,
            env=env,
            timeout=30,
            check=False,
        )
        assert r.returncode != 0
        assert os.read(leitura, 100) == b"intacto"
    finally:
        os.close(leitura)
        os.close(escrita)
    assert not (tmp_path / "releases").exists()


@pytest.mark.parametrize(
    "dominio", ["Exemplo.com", "a b.com", "a;id.com", "$(id).com", "a/b.com", "a_b.com"]
)
def test_dominio_invalido_recusa(tmp_path: Path, dominio: str) -> None:
    r = _rodar(tmp_path, f"implantar {SHA} {dominio}", _pacote())
    assert r.returncode != 0
    assert not (tmp_path / "releases").exists()


# --- versao ----------------------------------------------------------------------------


def test_versao_le_o_revision(tmp_path: Path) -> None:
    release = tmp_path / "releases" / "20261201-101010-aaaaaaa"
    release.mkdir(parents=True)
    (release / "REVISION").write_text(SHA + "\n")
    (tmp_path / "app").symlink_to(release)
    r = _rodar(tmp_path, "versao")
    assert r.returncode == 0
    assert r.stdout.decode() == SHA + "\n"


def test_versao_sem_revision_usa_o_sha7_do_nome(tmp_path: Path) -> None:
    release = tmp_path / "releases" / "20261201-101010-abc1234"
    release.mkdir(parents=True)
    (tmp_path / "app").symlink_to(release)
    r = _rodar(tmp_path, "versao")
    assert r.returncode == 0
    assert r.stdout.decode() == "abc1234\n"


def test_versao_release_legado_devolve_vazio(tmp_path: Path) -> None:
    release = tmp_path / "releases" / "legado-20261201101010"
    release.mkdir(parents=True)
    (tmp_path / "app").symlink_to(release)
    r = _rodar(tmp_path, "versao")
    assert r.returncode == 0
    assert r.stdout.decode() == "\n"


def test_versao_sem_link_devolve_vazio(tmp_path: Path) -> None:
    r = _rodar(tmp_path, "versao")
    assert r.returncode == 0
    assert r.stdout.decode() == "\n"


# --- implantar -------------------------------------------------------------------------


def test_implantar_extrai_grava_revision_e_chama_o_deploy(tmp_path: Path) -> None:
    r = _rodar(tmp_path, f"implantar {SHA} {DOMINIO}", _pacote())
    assert r.returncode == 0, r.stderr.decode()
    assert b"saida-do-falso" in r.stdout
    releases = list((tmp_path / "releases").iterdir())
    assert len(releases) == 1
    release = releases[0]
    assert re.fullmatch(r"\d{8}-\d{6}-0123456", release.name)
    assert (release / "backend" / "app.txt").read_text() == "app"
    assert (release / "frontend" / ".next" / "BUILD_ID").read_text() == "build"
    assert (release / "REVISION").read_text().strip() == SHA
    chamada = (tmp_path / "chamada.txt").read_text().split("\n")
    assert chamada[:2] == [str(release), DOMINIO]
    # nao deixa lixo do pacote para tras
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".")] == []


def test_implantar_devolve_o_codigo_do_deploy(tmp_path: Path) -> None:
    r = _rodar(tmp_path, f"implantar {SHA} {DOMINIO}", _pacote(codigo_saida=7))
    assert r.returncode == 7


def test_implantar_com_pacote_incompleto_falha_sem_release(tmp_path: Path) -> None:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        _adicionar(tar, "app.tar.gz", _targz({"x": (b"x", 0o644)}))
    r = _rodar(tmp_path, f"implantar {SHA} {DOMINIO}", buf.getvalue())
    assert r.returncode != 0
    assert not list((tmp_path / "releases").glob("*"))


# --- deploy-remoto instala o receptor --------------------------------------------------


def test_deploy_remoto_instala_o_receptor_depois_do_health_check() -> None:
    texto = DEPLOY_REMOTO.read_text(encoding="utf-8")
    assert "/usr/local/sbin/receber-deploy" in texto
    assert "infra/prod/receber-deploy.sh" in texto
    assert texto.index("worker nao subiu") < texto.index("/usr/local/sbin/receber-deploy")
    assert texto.index("/usr/local/sbin/receber-deploy") < texto.index("limpeza")
