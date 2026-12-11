"""`infra/prod/backup.sh`: backup diario (banco e midias) para o R2, com binarios falsos.

`docker`, `rclone`, `curl` e `systemctl` sao falsos no PATH (`_falsos_infra.py`): nada toca o R2, o
Docker nem o Healthchecks de verdade.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest

from tests.unit._falsos_infra import BACKUP_SH, RAIZ, Ambiente

HOJE = date(2026, 12, 11)
URL = "https://hc.test/abc"


@pytest.fixture
def amb(tmp_path: Path) -> Ambiente:
    return Ambiente(tmp_path)


def _semear_dumps(amb: Ambiente, dias: int) -> None:
    pasta = amb.arquivo_remoto("banco")
    pasta.mkdir(parents=True, exist_ok=True)
    for i in range(1, dias + 1):
        (pasta / f"{HOJE - timedelta(days=i)}.dump").write_text("antigo")


def _curls(amb: Ambiente) -> list[str]:
    return [c for c in amb.sem("curl") if URL in c]


def _apagou_algo(amb: Ambiente) -> bool:
    return bool(amb.sem("rclone deletefile") or amb.sem("rclone purge"))


def test_sucesso_sobe_dump_e_midias_e_bate_ponto(amb: Ambiente) -> None:
    r = amb.rodar(BACKUP_SH)
    assert r.returncode == 0, r.stderr + r.stdout

    dump = amb.arquivo_remoto("banco/2026-12-11.dump")
    assert dump.read_text().strip() == "DUMP-DO-BANCO"
    assert not amb.arquivo_remoto("banco/2026-12-11.dump.parcial").exists()

    pg = amb.sem("docker compose")[0]
    assert "infra/docker-compose.yml" in pg and "infra/prod/docker-compose.prod.yml" in pg
    assert f"--env-file {amb.shared}/.env" in pg
    assert "exec -T postgres pg_dump -Fc" in pg
    assert "-U usuario_pg" in pg and "banco_pg" in pg

    assert any("rcat r2cripto:banco/2026-12-11.dump.parcial" in c for c in amb.sem("rclone"))
    assert any(
        c.startswith("rclone moveto r2cripto:banco/2026-12-11.dump.parcial")
        and c.endswith("r2cripto:banco/2026-12-11.dump")
        for c in amb.sem("rclone")
    )
    sync = amb.sem("rclone sync")
    assert len(sync) == 1
    assert f"{amb.shared}/midias r2cripto:midias" in sync[0]
    assert "--backup-dir r2cripto:midias-removidas/2026-12-11" in sync[0]

    curls = _curls(amb)
    assert len(curls) == 2
    assert curls[0].endswith(f"{URL}/start")
    assert curls[1].endswith(URL)
    assert "tamanho" in (r.stdout + r.stderr).lower()


def test_ordem_dump_midias_ponto(amb: Ambiente) -> None:
    amb.rodar(BACKUP_SH)
    ch = amb.chamadas()
    idx = {
        "start": next(i for i, c in enumerate(ch) if c.endswith("/start")),
        "dump": next(i for i, c in enumerate(ch) if "pg_dump" in c),
        "move": next(i for i, c in enumerate(ch) if "moveto" in c),
        "sync": next(i for i, c in enumerate(ch) if "rclone sync" in c),
        "fim": max(i for i, c in enumerate(ch) if c.startswith("curl") and c.endswith(URL)),
    }
    assert idx["start"] < idx["dump"] < idx["move"] < idx["sync"] < idx["fim"]


def test_retencao_200_dias_deixa_17(amb: Ambiente) -> None:
    _semear_dumps(amb, 199)  # + o de hoje = 200 dias seguidos
    (amb.arquivo_remoto("banco") / "2026-11-01.dump.parcial").write_text("resto de falha")
    r = amb.rodar(BACKUP_SH)
    assert r.returncode == 0, r.stderr + r.stdout
    restantes = sorted(p.name for p in amb.arquivo_remoto("banco").iterdir())
    assert len([n for n in restantes if n.endswith(".dump")]) == 17
    assert "2026-12-11.dump" in restantes
    assert not [n for n in restantes if n.endswith(".parcial")]


def test_retencao_midias_removidas_apaga_mais_de_6_meses(amb: Ambiente) -> None:
    removidas = amb.arquivo_remoto("midias-removidas")
    for nome in ("2026-05-01", "2026-06-10", "2026-06-11", "2026-12-01"):
        (removidas / nome).mkdir(parents=True)
        (removidas / nome / "foto.jpg").write_text("x")
    r = amb.rodar(BACKUP_SH)
    assert r.returncode == 0, r.stderr + r.stdout
    assert sorted(p.name for p in removidas.iterdir()) == ["2026-06-11", "2026-12-01"]
    assert any(c == "rclone purge r2cripto:midias-removidas/2026-05-01" for c in amb.chamadas())


def test_primeiro_dia_sem_pasta_midias_removidas_nao_falha(amb: Ambiente) -> None:
    assert not amb.arquivo_remoto("midias-removidas").exists()
    r = amb.rodar(BACKUP_SH)
    assert r.returncode == 0, r.stderr + r.stdout
    assert _curls(amb)[-1].endswith(URL)


def test_pg_dump_falha_manda_fail_e_nao_apaga(amb: Ambiente) -> None:
    _semear_dumps(amb, 199)
    antes = sorted(p.name for p in amb.arquivo_remoto("banco").iterdir())
    r = amb.rodar(BACKUP_SH, FALHA_PGDUMP="1")
    assert r.returncode != 0
    curls = _curls(amb)
    assert curls[0].endswith("/start") and curls[-1].endswith(f"{URL}/fail")
    assert not any(c.endswith(URL) for c in curls)  # nenhum ping de sucesso
    assert not amb.sem("rclone moveto")
    assert not amb.arquivo_remoto("banco/2026-12-11.dump").exists()
    assert not amb.sem("rclone sync")
    assert not _apagou_algo(amb)
    depois = sorted(
        p.name for p in amb.arquivo_remoto("banco").iterdir() if not p.name.endswith(".parcial")
    )
    assert depois == antes


def test_envio_falha_deixa_parcial_e_nao_promove(amb: Ambiente) -> None:
    _semear_dumps(amb, 199)
    r = amb.rodar(BACKUP_SH, FALHA_RCAT="1")
    assert r.returncode != 0
    assert _curls(amb)[-1].endswith(f"{URL}/fail")
    assert amb.arquivo_remoto("banco/2026-12-11.dump.parcial").exists()
    assert not amb.arquivo_remoto("banco/2026-12-11.dump").exists()
    assert not amb.sem("rclone moveto")
    assert not _apagou_algo(amb)


def test_falha_ao_promover_manda_fail(amb: Ambiente) -> None:
    r = amb.rodar(BACKUP_SH, FALHA_MOVETO="1")
    assert r.returncode != 0
    assert _curls(amb)[-1].endswith(f"{URL}/fail")
    assert not amb.sem("rclone sync")
    assert not _apagou_algo(amb)


def test_falha_nas_midias_manda_fail_e_nao_roda_retencao(amb: Ambiente) -> None:
    _semear_dumps(amb, 199)
    r = amb.rodar(BACKUP_SH, FALHA_SYNC="1")
    assert r.returncode != 0
    assert _curls(amb)[-1].endswith(f"{URL}/fail")
    assert not _apagou_algo(amb)
    assert len(list(amb.arquivo_remoto("banco").iterdir())) == 200


def test_pasta_de_midias_ausente_falha_sem_sincronizar(amb: Ambiente) -> None:
    (amb.shared / "midias").rmdir()
    r = amb.rodar(BACKUP_SH)
    assert r.returncode != 0
    assert not amb.sem("rclone sync")
    assert _curls(amb)[-1].endswith(f"{URL}/fail")
    assert not _apagou_algo(amb)


def test_sem_url_do_healthchecks_roda_e_avisa_no_log(tmp_path: Path) -> None:
    amb = Ambiente(tmp_path, healthcheck=None)
    r = amb.rodar(BACKUP_SH)
    assert r.returncode == 0, r.stderr + r.stdout
    assert amb.arquivo_remoto("banco/2026-12-11.dump").exists()
    assert not amb.sem("curl")
    assert "BACKUP_HEALTHCHECK_URL" in (r.stdout + r.stderr)


def test_healthchecks_fora_do_ar_nao_derruba_o_backup(amb: Ambiente) -> None:
    r = amb.rodar(BACKUP_SH, FALHA_CURL="1")
    assert r.returncode == 0, r.stderr + r.stdout
    assert amb.arquivo_remoto("banco/2026-12-11.dump").exists()


def test_usa_a_data_de_brasilia_por_padrao(amb: Ambiente) -> None:
    env = amb.env()
    del env["BACKUP_HOJE"]
    import subprocess

    r = subprocess.run(
        ["bash", str(BACKUP_SH)], capture_output=True, text=True, env=env, timeout=60, check=False
    )
    assert r.returncode == 0, r.stderr
    nomes = [p.name for p in amb.arquivo_remoto("banco").iterdir()]
    assert (
        len(nomes) == 1 and nomes[0].endswith(".dump") and len(nomes[0]) == len("AAAA-MM-DD.dump")
    )


def test_o_env_e_a_chave_mestra_nao_entram_no_backup(amb: Ambiente) -> None:
    amb.rodar(BACKUP_SH)
    sync = amb.sem("rclone sync")[0]
    assert ".env" not in sync.replace(".env.example", "")
    assert "CHAVE_MESTRA" not in "\n".join(amb.chamadas())
    # so duas origens vao para o R2: o dump (stdin) e a pasta de midias
    assert len(sync.split()) >= 4 and sync.split()[2] == f"{amb.shared}/midias"


def test_pg_dump_que_falha_depois_de_mandar_bytes_nao_promove(amb: Ambiente) -> None:
    """O dump que falha depois de mandar bytes (o falso imprime e sai 1) nao pode virar `.dump`."""
    amb.rodar(BACKUP_SH, FALHA_PGDUMP="1")
    assert amb.arquivo_remoto("banco/2026-12-11.dump.parcial").read_text().startswith("DUMP")
    assert not amb.arquivo_remoto("banco/2026-12-11.dump").exists()


def test_service_do_backup_so_roda_depois_do_backup_env_existir() -> None:
    """O deploy liga o timer no merge, antes de o dono configurar o R2: sem o `backup.env` o service
    e pulado (sem pg_dump sem destino, sem falha silenciosa toda noite)."""
    texto = (RAIZ / "infra" / "prod" / "atendimento-backup.service").read_text(encoding="utf-8")
    assert "ConditionPathExists=/opt/atendimento/shared/backup.env" in texto.splitlines()
    # A condicao e do [Unit]: no [Service] o systemd a ignora.
    assert texto.index("ConditionPathExists=") < texto.index("[Service]")
