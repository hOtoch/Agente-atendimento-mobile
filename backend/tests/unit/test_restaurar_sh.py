"""`infra/prod/restaurar.sh`: restauracao do backup do R2, com binarios falsos."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.unit._falsos_infra import RESTAURAR_SH, Ambiente


@pytest.fixture
def amb(tmp_path: Path) -> Ambiente:
    a = Ambiente(tmp_path)
    copia = a.arquivo_remoto("banco/2026-12-11.dump")
    copia.parent.mkdir(parents=True)
    copia.write_text("DUMP-GUARDADO")
    return a


def test_restaura_em_banco_de_conferencia(amb: Ambiente) -> None:
    r = amb.rodar(RESTAURAR_SH, "2026-12-11")
    assert r.returncode == 0, r.stderr + r.stdout

    criar = [c for c in amb.sem("docker") if "CREATE DATABASE" in c]
    assert len(criar) == 1 and '"restauracao_2026_12_11"' in criar[0]
    assert "-U usuario_pg" in criar[0]

    restore = [c for c in amb.sem("docker") if "pg_restore" in c]
    assert len(restore) == 1
    assert "-d restauracao_2026_12_11" in restore[0] and "--clean" not in restore[0]
    assert (amb.fake / "restore_in").read_text() == "DUMP-GUARDADO"
    assert "rclone cat r2cripto:banco/2026-12-11.dump" in amb.chamadas()

    saida = r.stdout
    assert "restauracao_2026_12_11" in saida
    assert "lojas: 3" in saida and "leads: 12" in saida and "mensagens: 40" in saida
    contagens = [c for c in amb.sem("docker") if "count(*)" in c]
    assert len(contagens) == 3 and all("-d restauracao_2026_12_11" in c for c in contagens)
    assert not amb.sem("systemctl")  # producao intacta


def test_banco_com_nome_escolhido(amb: Ambiente) -> None:
    r = amb.rodar(RESTAURAR_SH, "2026-12-11", "--banco", "conferencia_x")
    assert r.returncode == 0, r.stderr
    assert any('"conferencia_x"' in c for c in amb.sem("docker") if "CREATE" in c)


@pytest.mark.parametrize(
    "nome", ["x; drop database banco_pg", 'a"b', "Maiuscula", "", "1abc", "a-b"]
)
def test_nome_de_banco_invalido_recusa(amb: Ambiente, nome: str) -> None:
    r = amb.rodar(RESTAURAR_SH, "2026-12-11", "--banco", nome)
    assert r.returncode == 2
    assert not amb.sem("docker")


@pytest.mark.parametrize(
    "data", ["ontem", "2026-13-01", "2026-12-1", "2026-12-11; id", "", "26-12-11"]
)
def test_data_invalida_recusa(amb: Ambiente, data: str) -> None:
    r = amb.rodar(RESTAURAR_SH, data)
    assert r.returncode == 2
    assert not amb.chamadas()


def test_sem_data_recusa(amb: Ambiente) -> None:
    assert amb.rodar(RESTAURAR_SH).returncode == 2


def test_copia_inexistente_nao_cria_banco(amb: Ambiente) -> None:
    r = amb.rodar(RESTAURAR_SH, "2026-11-30")
    assert r.returncode == 1
    assert not [c for c in amb.sem("docker") if "CREATE" in c or "pg_restore" in c]
    assert "2026-11-30" in r.stderr


@pytest.mark.parametrize(
    "args",
    [
        ["--sobre-producao"],
        ["--sobre-producao", "confirmo"],
        ["--sobre-producao", "sim"],
        ["--sobre-producao", "CONFIRMO-"],
    ],
)
def test_sobre_producao_sem_confirmacao_recusa(amb: Ambiente, args: list[str]) -> None:
    r = amb.rodar(RESTAURAR_SH, "2026-12-11", *args)
    assert r.returncode == 2
    assert "CONFIRMO" in r.stderr
    assert not amb.chamadas()  # nem rclone, nem docker, nem systemctl


def test_sobre_producao_com_banco_junto_recusa(amb: Ambiente) -> None:
    r = amb.rodar(RESTAURAR_SH, "2026-12-11", "--banco", "x", "--sobre-producao", "CONFIRMO")
    assert r.returncode == 2
    assert not amb.chamadas()


def test_sobre_producao_para_servicos_restaura_e_sobe(amb: Ambiente) -> None:
    r = amb.rodar(RESTAURAR_SH, "2026-12-11", "--sobre-producao", "CONFIRMO")
    assert r.returncode == 0, r.stderr + r.stdout
    ch = amb.chamadas()
    parar = next(
        i for i, c in enumerate(ch) if c == "systemctl stop atendimento-api atendimento-worker"
    )
    restore = next(i for i, c in enumerate(ch) if "pg_restore" in c)
    subir = next(
        i for i, c in enumerate(ch) if c == "systemctl start atendimento-api atendimento-worker"
    )
    assert parar < restore < subir
    assert "-d banco_pg" in ch[restore] and "--clean --if-exists" in ch[restore]
    assert not [c for c in ch if "CREATE DATABASE" in c]
    assert "lojas: 3" in r.stdout


def test_sobre_producao_com_falha_deixa_servicos_parados(amb: Ambiente) -> None:
    r = amb.rodar(RESTAURAR_SH, "2026-12-11", "--sobre-producao", "CONFIRMO", FALHA_PGRESTORE="1")
    assert r.returncode != 0
    assert not amb.sem("systemctl start")
    assert "systemctl start" in r.stderr  # diz o que fazer a seguir


def test_midias_copia_para_a_pasta(amb: Ambiente, tmp_path: Path) -> None:
    destino = tmp_path / "midias-restauradas"
    r = amb.rodar(RESTAURAR_SH, "2026-12-11", "--midias", str(destino))
    assert r.returncode == 0, r.stderr
    assert f"rclone copy r2cripto:midias {destino}" in amb.chamadas()
