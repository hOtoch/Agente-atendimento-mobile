"""Gravador: roda o roteiro falso ate antes do turno N e grava o caso de passo."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.adapters.outbound.llm.fake import FakeLLM
from evals.cenarios import CENARIOS
from evals.passo.caso import carregar_casos, roteiro_do_caso
from evals.passo.executor import executar_passo
from evals.passo.gravar import ErroGravacao, gravar, main
from evals.roteiro_power import caso_por_id


async def test_gravar_roteiro_turno_3_carrega_e_passa_no_modo_falso(tmp_path: Path) -> None:
    arquivo = await gravar(caso_por_id("desconto_degraus"), 3, saida=tmp_path)
    assert arquivo.parent == tmp_path and arquivo.suffix == ".json"
    (caso,) = carregar_casos(tmp_path)
    assert caso.origem == "roteiro:desconto_degraus#3"
    assert caso.entrada == ("dá um desconto?",)
    assert len(caso.historico) > 0  # os 2 turnos anteriores
    assert caso.checagens == () and caso.rubrica == ()  # escritos a mao depois
    r = await executar_passo(caso, FakeLLM(roteiro_do_caso(caso)))
    assert r.erro is None
    assert [f.nome for f in r.turno.ferramentas] == ["liberar_desconto"]
    assert len(r.turno.mensagens_agente) == 1


async def test_gravar_turno_1_tem_historico_vazio(tmp_path: Path) -> None:
    await gravar(caso_por_id("desconto_degraus"), 1, saida=tmp_path)
    (caso,) = carregar_casos(tmp_path)
    assert caso.historico == ()
    assert caso.entrada == ("quero um iphone 15 de 256gb",)
    r = await executar_passo(caso, FakeLLM(roteiro_do_caso(caso)))
    assert r.erro is None and r.turno.mensagens_agente


async def test_gravar_cenario_usa_o_roteiro_fake_do_cenario(tmp_path: Path) -> None:
    cenario = next(c for c in CENARIOS if c.id == "pede_brinde")
    await gravar(cenario, len(cenario.roteiro), saida=tmp_path)
    (caso,) = carregar_casos(tmp_path)
    assert caso.origem.startswith("cenario:pede_brinde#")
    r = await executar_passo(caso, FakeLLM(roteiro_do_caso(caso)))
    assert r.erro is None and r.turno.mensagens_agente


async def test_gravar_grava_a_resposta_ja_resolvida(tmp_path: Path) -> None:
    """Respostas que dependem das ferramentas (callables do roteiro) saem como texto fixo."""
    caso_antigo = caso_por_id("desconto_degraus")
    n = len(caso_antigo.cenario.roteiro)
    await gravar(caso_antigo, n, saida=tmp_path)
    (caso,) = carregar_casos(tmp_path)
    assert all(isinstance(r, dict) for r in caso.roteiro_fake)


async def test_gravar_recusa_caso_com_executor_proprio(tmp_path: Path) -> None:
    with pytest.raises(ErroGravacao, match="executor"):
        await gravar(caso_por_id("picadas"), 1, saida=tmp_path)


async def test_gravar_recusa_turno_fora_do_intervalo(tmp_path: Path) -> None:
    caso = caso_por_id("desconto_degraus")
    for turno in (0, len(caso.cenario.roteiro) + 1):
        with pytest.raises(ErroGravacao, match="turno"):
            await gravar(caso, turno, saida=tmp_path)


def test_cli_roteiro_e_turno(tmp_path: Path) -> None:
    saida = main(["--roteiro", "desconto_degraus", "--turno", "3", "--saida", str(tmp_path)])
    assert saida == 0
    (caso,) = carregar_casos(tmp_path)
    assert caso.id.startswith("roteiro_desconto_degraus")


def test_cli_cenario(tmp_path: Path) -> None:
    assert main(["--cenario", "pede_brinde", "--turno", "1", "--saida", str(tmp_path)]) == 0
    assert len(carregar_casos(tmp_path)) == 1


def test_cli_gravidade(tmp_path: Path) -> None:
    args = ["--roteiro", "desconto_degraus", "--turno", "3", "--gravidade", "critico"]
    assert main([*args, "--saida", str(tmp_path)]) == 0
    assert carregar_casos(tmp_path)[0].gravidade.value == "critico"


def test_cli_erros_saem_com_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    base = ["--saida", str(tmp_path)]
    assert main(["--roteiro", "nao_existe", "--turno", "1", *base]) == 2
    assert "nao_existe" in capsys.readouterr().err
    assert main(["--roteiro", "picadas", "--turno", "1", *base]) == 2
    assert "executor" in capsys.readouterr().err
    assert main(["--roteiro", "desconto_degraus", "--turno", "99", *base]) == 2
    assert main(["--cenario", "so_oi", "--turno", "1", *base]) == 0  # tem roteiro fake
