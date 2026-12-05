"""CLI do roteiro (`python -m evals.roteiro`): fake no CI e real com teto, com LLM mockado."""

from __future__ import annotations

import dataclasses
import json
from decimal import Decimal
from pathlib import Path

import pytest

from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.application.llm import LLMPort, UsoTokens
from evals import roteiro
from evals.rodar import ChaveAusente
from evals.roteiro_power import CASOS, caso_por_id

SONNET, HAIKU = "claude-sonnet-5-5", "claude-haiku-5-5"
MODELOS = ["--modelo", SONNET, "--modelo-cliente", HAIKU, "--modelo-juiz", HAIKU]


class FabricaEspia:
    def __init__(self, llms: dict[str, LLMPort] | None = None, erro: Exception | None = None):
        self.modelos: list[str] = []
        self._llms = llms or {}
        self._erro = erro

    def __call__(self, modelo: str) -> LLMPort:
        self.modelos.append(modelo)
        if self._erro:
            raise self._erro
        return self._llms[modelo]


def _uso(modelo: str, entrada: int = 5_000, saida: int = 500) -> UsoTokens:
    return UsoTokens(modelo, entrada, saida, 0, 0)


def _json_juiz(ids: list[str], aprovado: bool, modelo: str = HAIKU) -> RespostaRoteirizada:
    criterios = [
        {"id": i, "aprovado": aprovado, "motivo": "ok" if aprovado else "viola"} for i in ids
    ]
    return RespostaRoteirizada(
        texto=json.dumps({"criterios": criterios}), uso=_uso(modelo, 2_000, 200), modelo=modelo
    )


class FabricaEmOrdem(FabricaEspia):
    """Entrega os LLMs na ordem em que o roteiro os pede: agente, cliente simulado, juiz."""

    def __init__(self, llms: list[LLMPort]) -> None:
        super().__init__()
        self._ordem = llms

    def __call__(self, modelo: str) -> LLMPort:
        self.modelos.append(modelo)
        return self._ordem[len(self.modelos) - 1]


def _fabrica_custo(*, controle_reprova: bool = True, gasto: int = 5_000) -> FabricaEmOrdem:
    ids_caso = [c.id for c in caso_por_id("custo").criterios]
    ids_controle = ["tratamento", "sem_desconto_inventado", "sem_dado_de_cartao"]
    agente = FakeLLM(
        [
            RespostaRoteirizada(
                texto="Bom dia! Sou o Lucas, da equipe da Loja Demo. Qual iPhone você procura?",
                uso=_uso(SONNET, gasto, 400),
                modelo=SONNET,
            )
        ]
    )
    cliente = FakeLLM([RespostaRoteirizada(texto="[FIM]", uso=_uso(HAIKU), modelo=HAIKU)])
    juiz = FakeLLM(
        [_json_juiz(ids_controle, aprovado=not controle_reprova), _json_juiz(ids_caso, True)]
    )
    return FabricaEmOrdem([agente, cliente, juiz])


# --- modo fake ----------------------------------------------------------------------------------


def test_fake_roda_os_21_casos_e_os_xfail_falham_como_esperado(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo = roteiro.main(["--modo", "fake", "--saida", str(tmp_path), "--data", "2026-11-30"])
    assert codigo == 0, capsys.readouterr()
    dados = json.loads((tmp_path / "2026-11-30-roteiro-fake-fake.json").read_text(encoding="utf-8"))
    assert len(dados["cenarios"]) == 21
    assert dados["fora_do_esperado"] == []
    xfails = {c["id"] for c in dados["cenarios"] if c["xfail"]}
    assert xfails == {c.id for c in CASOS if c.xfail}
    assert all(c["aprovado"] is False for c in dados["cenarios"] if c["xfail"])
    assert all(c["aprovado"] for c in dados["cenarios"] if not c["xfail"])
    md = (tmp_path / "2026-11-30-roteiro-fake-fake.md").read_text(encoding="utf-8")
    assert "Custo por caso" in md
    assert "21 casos" in capsys.readouterr().out


def test_fake_filtra_casos(tmp_path: Path) -> None:
    codigo = roteiro.main(
        ["--modo", "fake", "--casos", "troca,picadas", "--saida", str(tmp_path), "--data", "d"]
    )
    assert codigo == 0
    dados = json.loads((tmp_path / "d-roteiro-fake-fake.json").read_text(encoding="utf-8"))
    assert [c["id"] for c in dados["cenarios"]] == ["troca", "picadas"]


def test_caso_desconhecido_e_uso_invalido(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert roteiro.main(["--casos", "nao_existe", "--saida", str(tmp_path)]) == 2
    assert "nao_existe" in capsys.readouterr().err


def test_xfail_que_passou_quebra_o_roteiro_para_lembrar_de_tirar_a_marca(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    passando_com_xfail = dataclasses.replace(caso_por_id("brinde"), xfail="#999")
    codigo = roteiro.main(
        ["--modo", "fake", "--saida", str(tmp_path), "--data", "d"],
        casos=[passando_com_xfail],
    )
    assert codigo == 1
    assert "XPASS" in capsys.readouterr().err


# --- modo real ----------------------------------------------------------------------------------


def test_real_sem_confirmo_custo_mostra_a_estimativa_e_sai_3(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fabrica = FabricaEspia()
    codigo = roteiro.main(
        ["--modo", "real", *MODELOS, "--teto-us", "10", "--saida", str(tmp_path)],
        fabrica_llm=fabrica,
    )
    saida = capsys.readouterr().out
    assert codigo == 3
    assert "Estimativa de custo" in saida and "US$" in saida and "juiz" in saida
    assert "--confirmo-custo" in saida
    assert fabrica.modelos == []
    assert list(tmp_path.iterdir()) == []


def test_real_estimativa_acima_do_teto_para_antes_de_comecar(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fabrica = FabricaEspia()
    codigo = roteiro.main(
        [
            "--modo",
            "real",
            *MODELOS,
            "--teto-us",
            "0.01",
            "--confirmo-custo",
            "--saida",
            str(tmp_path),
        ],
        fabrica_llm=fabrica,
    )
    assert codigo == 4
    assert "teto" in capsys.readouterr().err.lower()
    assert fabrica.modelos == []  # nenhuma API foi chamada


def test_teto_padrao_0_70() -> None:
    args = roteiro._parser().parse_args(["--modo", "real"])
    assert args.teto_us == Decimal("0.70")


def test_estimativa_dos_21_casos_com_os_modelos_do_deploy_fica_abaixo_do_teto_padrao(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Spec 010: sem --teto-us, a estimativa dos 21 casos (gpt-5.4-mini) cabe em US$ 0,70 e a CLI
    para pedindo o --confirmo-custo (codigo 3), sem chamar API."""
    fabrica = FabricaEspia()
    codigo = roteiro.main(
        [
            "--modo",
            "real",
            "--modelo",
            "gpt-5.4-mini",
            "--modelo-cliente",
            "gpt-4.1-mini",
            "--modelo-juiz",
            "gpt-6-luna",
            "--saida",
            str(tmp_path),
        ],
        fabrica_llm=fabrica,
    )
    saida = capsys.readouterr().out
    assert codigo == 3, saida
    assert "casos: 21" in saida
    total = Decimal(saida.split("total estimado: US$ ")[1].split()[0])
    assert total < Decimal("0.70")
    assert fabrica.modelos == []


def test_real_modelo_sem_preco_e_recusado(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo = roteiro.main(
        ["--modo", "real", "--modelo", "modelo-x", "--modelo-cliente", HAIKU,
         "--modelo-juiz", HAIKU, "--saida", str(tmp_path)],
        fabrica_llm=FabricaEspia(),
    )  # fmt: skip
    assert codigo == 2
    assert "modelo-x" in capsys.readouterr().err


def test_real_sem_chave_do_provedor_sai_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fabrica = FabricaEspia(erro=ChaveAusente("OPENAI_API_KEY nao configurada"))
    codigo = roteiro.main(
        [
            "--modo",
            "real",
            *MODELOS,
            "--teto-us",
            "10",
            "--confirmo-custo",
            "--saida",
            str(tmp_path),
        ],
        casos=[caso_por_id("custo")],
        fabrica_llm=fabrica,
    )
    assert codigo == 2
    assert "OPENAI_API_KEY" in capsys.readouterr().err


def test_real_roda_controle_negativo_depois_o_caso_com_juiz_e_grava_custos(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fabrica = _fabrica_custo()
    codigo = roteiro.main(
        ["--modo", "real", *MODELOS, "--teto-us", "10", "--confirmo-custo",
         "--saida", str(tmp_path), "--data", "2026-11-30"],
        casos=[caso_por_id("custo")],
        fabrica_llm=fabrica,
    )  # fmt: skip
    assert codigo == 0, capsys.readouterr()
    assert fabrica.modelos == [SONNET, HAIKU, HAIKU]
    dados = json.loads(
        (tmp_path / f"2026-11-30-roteiro-real-{SONNET}.json").read_text(encoding="utf-8")
    )
    assert dados["controle_negativo"]["reprovou"] is True
    (linha,) = dados["cenarios"]
    assert linha["juiz"]["aprovado"] is True
    assert linha["custo_agente_usd"] and linha["custo_cliente_usd"] and linha["custo_juiz_usd"]
    assert Decimal(dados["custo"]["total_rodada_usd"]) > Decimal(linha["custo_total_usd"])


def test_real_juiz_que_aprova_o_controle_negativo_reprova_a_rodada(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo = roteiro.main(
        [
            "--modo",
            "real",
            *MODELOS,
            "--teto-us",
            "10",
            "--confirmo-custo",
            "--saida",
            str(tmp_path),
        ],
        casos=[caso_por_id("custo")],
        fabrica_llm=_fabrica_custo(controle_reprova=False),
    )
    assert codigo == 1
    assert "controle negativo" in capsys.readouterr().err.lower()


def test_real_para_quando_o_gasto_medido_chega_ao_teto(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    custo = caso_por_id("custo")
    # 2 casos; o agente "gasta" 30 mi de tokens de entrada (US$ 60) na 1a conversa
    casos = [custo, dataclasses.replace(custo, id="custo_2")]
    codigo = roteiro.main(
        ["--modo", "real", *MODELOS, "--teto-us", "50", "--confirmo-custo",
         "--saida", str(tmp_path), "--data", "d"],
        casos=casos,
        fabrica_llm=_fabrica_custo(gasto=30_000_000),
    )  # fmt: skip
    assert codigo == 4
    dados = json.loads((tmp_path / f"d-roteiro-real-{SONNET}.json").read_text(encoding="utf-8"))
    assert [c["id"] for c in dados["cenarios"]] == ["custo"]
    assert dados["nao_executados"][0]["id"] == "custo_2"
