"""CLI `python -m evals.passo`: fake no CI e real com teto, sempre com LLMs falsos."""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.application.llm import ErroLLM, LLMPort, UsoTokens
from evals.juiz import CONTROLE_NEGATIVO, Criterio
from evals.passo.__main__ import arquivos_do_relatorio, main
from evals.passo.caso import CasoPasso, ChecagemTurno, Gravidade, carregar_casos, perfil_de_dict
from evals.passo.estimativa import estimar_rodada
from evals.passo.fumaca import cenarios_da_fumaca
from evals.passo.llm import ChaveAusente
from evals.passo.runner import codigo_de_saida, rodar_rodada, rubrica_do_caso

from ._apoio import caso_basico, cenario_so_oi

SONNET, HAIKU, JUIZ = "claude-sonnet-5-5", "claude-haiku-5-5", "gpt-6-luna"
MODELOS = ["--modelo", SONNET, "--modelo-juiz", JUIZ, "--modelo-cliente", HAIKU]
REAL = ["--modo", "real", *MODELOS, "--confirmo-custo", "--sem-fumaca"]
IDS_CONTROLE = [c.id for c in CONTROLE_NEGATIVO.criterios]


class Fabrica:
    def __init__(self, llms: dict[str, LLMPort] | None = None, erro: Exception | None = None):
        self.modelos: list[str] = []
        self._llms = llms or {}
        self._erro = erro

    def __call__(self, modelo: str) -> LLMPort:
        self.modelos.append(modelo)
        if self._erro:
            raise self._erro
        return self._llms[modelo]


def _proibida(modelo: str) -> LLMPort:
    raise AssertionError(f"o modo falso nao pode pedir LLM ({modelo})")


def _texto(texto: str, entrada: int = 1_000) -> RespostaRoteirizada:
    return RespostaRoteirizada(
        texto=texto, uso=UsoTokens(SONNET, entrada, 100, 0, 0), modelo=SONNET
    )


def _juiz(ids: list[str], aprovado: bool) -> RespostaRoteirizada:
    criterios = [
        {"id": i, "aprovado": aprovado, "motivo": "ok" if aprovado else "viola"} for i in ids
    ]
    return RespostaRoteirizada(
        texto=json.dumps({"criterios": criterios}),
        uso=UsoTokens(JUIZ, 2_000, 200, 0, 0),
        modelo=JUIZ,
    )


def _critico(**mudancas: Any) -> CasoPasso:
    """Reprova quando a IA diz 'ruim'."""
    return caso_basico(
        id="caso_critico",
        gravidade=Gravidade.CRITICO,
        checagens=(ChecagemTurno("sem_frases_proibidas", {"padroes": ["ruim"]}),),
        **mudancas,
    )


def _rodar(argv: list[str], casos: list[CasoPasso], fabrica: Fabrica, tmp: Path) -> int:
    return main([*argv, "--saida", str(tmp)], fabrica_llm=fabrica, casos=casos)


def _relatorio(tmp: Path) -> dict[str, Any]:
    (arquivo,) = [a for a in tmp.glob("*.json") if a.name != "linha_de_base.json"]
    return json.loads(arquivo.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


# --- modo falso -----------------------------------------------------------------------------------


def test_modo_fake_todos_os_casos(tmp_path: Path) -> None:
    codigo = main(
        ["--modo", "fake", "--sem-fumaca", "--saida", str(tmp_path)], fabrica_llm=_proibida
    )
    assert codigo == 0
    dados = _relatorio(tmp_path)
    ids = {c.id for c in carregar_casos()}
    assert {c["id"] for c in dados["casos"]} == ids
    assert all(c["situacao"] == "aprovado" for c in dados["casos"])
    assert dados["modo"] == "fake" and dados["custo"]["total_rodada_usd"] == "0.000000"
    assert list(tmp_path.glob("*.md"))
    assert json.loads((tmp_path / "linha_de_base.json").read_text()).keys() == ids


def test_modo_fake_com_a_fumaca(tmp_path: Path) -> None:
    primeiro = carregar_casos()[0].id
    codigo = main(
        ["--modo", "fake", "--casos", primeiro, "--saida", str(tmp_path)], fabrica_llm=_proibida
    )
    assert codigo == 0
    dados = _relatorio(tmp_path)
    fumaca = [c for c in dados["casos"] if c["tipo"] == "fumaca"]
    assert [c["id"] for c in fumaca] == [
        f"fumaca:{c.id}" for c in cenarios_da_fumaca(modo_falso=True)
    ]
    assert all(c["situacao"] == "aprovado" and c["tentativas"] == [True] * 3 for c in fumaca)


def test_sem_fumaca_nao_roda_a_fumaca(tmp_path: Path) -> None:
    main(["--modo", "fake", "--sem-fumaca", "--saida", str(tmp_path)], fabrica_llm=_proibida)
    assert not [c for c in _relatorio(tmp_path)["casos"] if c["tipo"] == "fumaca"]


def test_saida_1_com_critico_reprovado(tmp_path: Path) -> None:
    caso = caso_basico(
        id="quebrado",
        gravidade=Gravidade.CRITICO,
        checagens=(ChecagemTurno("sem_frases_proibidas", {"padroes": ["Combinado"]}),),
    )
    codigo = main(
        ["--modo", "fake", "--sem-fumaca", "--saida", str(tmp_path)],
        fabrica_llm=_proibida,
        casos=[caso],
    )
    assert codigo == 1
    (c,) = _relatorio(tmp_path)["casos"]
    assert c["situacao"] == "reprovado" and c["tentativas"] == [False, False, False]


def test_desejavel_reprovado_em_tudo_nao_bloqueia(tmp_path: Path) -> None:
    caso = replace(_critico(), gravidade=Gravidade.DESEJAVEL, roteiro_fake=({"texto": "ruim"},))
    assert (
        main(
            ["--modo", "fake", "--sem-fumaca", "--saida", str(tmp_path)],
            fabrica_llm=_proibida,
            casos=[caso],
        )
        == 0
    )


def test_xpass_sai_1_e_falha_esperada_sai_0(tmp_path: Path) -> None:
    passa = caso_basico(id="x", xfail="issue conhecida")
    falha = _critico(xfail="issue conhecida", roteiro_fake=({"texto": "ruim"},))
    args = ["--modo", "fake", "--sem-fumaca", "--saida", str(tmp_path)]
    assert main(args, fabrica_llm=_proibida, casos=[passa]) == 1
    assert main(args, fabrica_llm=_proibida, casos=[falha]) == 0


def test_repeticoes_do_modo_falso(tmp_path: Path) -> None:
    args = ["--modo", "fake", "--sem-fumaca", "--repeticoes", "2", "--saida", str(tmp_path)]
    assert main(args, fabrica_llm=_proibida, casos=[caso_basico()]) == 0
    assert _relatorio(tmp_path)["casos"][0]["tentativas"] == [True, True]


# --- modo real (LLMs falsos) ----------------------------------------------------------------------


def test_saida_1_critico_falha_em_duas_de_tres(tmp_path: Path) -> None:
    agente = FakeLLM([_texto("ruim"), _texto("ruim"), _texto("ok")])
    fabrica = Fabrica({SONNET: agente, JUIZ: FakeLLM([])})
    assert _rodar(REAL, [_critico()], fabrica, tmp_path) == 1
    (c,) = _relatorio(tmp_path)["casos"]
    assert c["situacao"] == "reprovado" and c["tentativas"] == [False, False, True]
    assert len(agente.chamadas) == 3  # k = 3 por padrao


def test_critico_falha_em_uma_de_tres_passa_e_a_falha_aparece(tmp_path: Path) -> None:
    agente = FakeLLM([_texto("ok"), _texto("ruim"), _texto("ok")])
    fabrica = Fabrica({SONNET: agente, JUIZ: FakeLLM([])})
    assert _rodar(REAL, [_critico()], fabrica, tmp_path) == 0
    (c,) = _relatorio(tmp_path)["casos"]
    assert c["situacao"] == "aprovado" and c["tentativas"] == [True, False, True]
    md = next(tmp_path.glob("*.md")).read_text(encoding="utf-8")
    assert "Falhas isoladas" in md and "sem_frases_proibidas" in md


def test_desejavel_com_queda_contra_a_linha_de_base_so_avisa(tmp_path: Path) -> None:
    caso = replace(_critico(), gravidade=Gravidade.DESEJAVEL)
    base = tmp_path / "base.json"
    base.write_text(json.dumps({"caso_critico": 1.0}), encoding="utf-8")
    saida = tmp_path / "saida"
    agente = FakeLLM([_texto("ok"), _texto("ruim"), _texto("ok")])
    fabrica = Fabrica({SONNET: agente, JUIZ: FakeLLM([])})
    codigo = _rodar([*REAL, "--linha-de-base", str(base)], [caso], fabrica, saida)
    assert codigo == 0
    dados = _relatorio(saida)
    assert dados["quedas"] == [{"caso_id": "caso_critico", "base": 1.0, "atual": 0.6667}]
    # o arquivo novo da linha de base fica no --saida; o antigo nao e tocado
    assert json.loads((saida / "linha_de_base.json").read_text()) == {"caso_critico": 0.6667}
    assert json.loads(base.read_text()) == {"caso_critico": 1.0}


def test_sem_linha_de_base_nao_ha_quedas(tmp_path: Path) -> None:
    agente = FakeLLM([_texto("ruim"), _texto("ok"), _texto("ok")])
    fabrica = Fabrica({SONNET: agente, JUIZ: FakeLLM([])})
    assert _rodar(REAL, [_critico()], fabrica, tmp_path) == 0
    assert _relatorio(tmp_path)["quedas"] == []


def test_estimativa_acima_do_teto_sai_4(tmp_path: Path) -> None:
    fabrica = Fabrica()
    codigo = _rodar([*REAL, "--teto-us", "0.00001"], [_critico()], fabrica, tmp_path)
    assert codigo == 4
    assert fabrica.modelos == []  # nenhuma chamada
    assert not list(tmp_path.glob("*.json"))


def test_sem_chave_sai_2(tmp_path: Path) -> None:
    fabrica = Fabrica(erro=ChaveAusente("ANTHROPIC_API_KEY nao configurada"))
    assert _rodar(REAL, [_critico()], fabrica, tmp_path) == 2


def test_sem_confirmo_custo_sai_3(tmp_path: Path) -> None:
    fabrica = Fabrica()
    argv = [a for a in REAL if a != "--confirmo-custo"]
    assert _rodar(argv, [_critico()], fabrica, tmp_path) == 3
    assert fabrica.modelos == []


def test_estimativa_aparece_na_saida(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    argv = [a for a in REAL if a != "--confirmo-custo"]
    _rodar(argv, [_critico()], Fabrica(), tmp_path)
    saida = capsys.readouterr().out
    assert "Estimativa de custo" in saida and "US$" in saida


def test_gasto_chega_ao_teto_nao_executado(tmp_path: Path) -> None:
    # a primeira tentativa gasta mais que o teto: as outras duas nem comecam
    agente = FakeLLM([_texto("ok", entrada=2_000_000)] * 3)
    fabrica = Fabrica({SONNET: agente, JUIZ: FakeLLM([])})
    codigo = _rodar([*REAL, "--teto-us", "1.00"], [_critico()], fabrica, tmp_path)
    assert codigo == 4
    assert len(agente.chamadas) == 1
    (c,) = _relatorio(tmp_path)["casos"]
    assert c["tentativas"] == [True, None, None]
    assert Decimal(_relatorio(tmp_path)["custo"]["total_rodada_usd"]) > Decimal("1")


def test_critico_reprovado_vale_mais_que_o_teto(tmp_path: Path) -> None:
    agente = FakeLLM([_texto("ruim", entrada=2_000_000)] * 3)
    fabrica = Fabrica({SONNET: agente, JUIZ: FakeLLM([])})
    argv = [*REAL, "--teto-us", "1.00", "--repeticoes", "3"]
    # 1 tentativa executada e ela falhou: reprovado; o teto cortou o resto, mas a falha e real
    assert _rodar(argv, [_critico()], fabrica, tmp_path) == 1


def test_erro_de_execucao_e_falha_nossa_nao_reprova(tmp_path: Path) -> None:
    agente = FakeLLM([RespostaRoteirizada(erro=ErroLLM("provedor fora do ar"))] * 6)
    fabrica = Fabrica({SONNET: agente, JUIZ: FakeLLM([])})
    codigo = _rodar(REAL, [_critico()], fabrica, tmp_path)
    assert codigo == 0
    (c,) = _relatorio(tmp_path)["casos"]
    assert c["situacao"] == "nao_executado" and c["tentativas"] == [None, None, None]


# --- juiz do turno ----------------------------------------------------------------------------


def _com_rubrica(**mudancas: Any) -> CasoPasso:
    return caso_basico(
        id="com_juiz",
        gravidade=Gravidade.CRITICO,
        rubrica=(Criterio("cordial", "Responde com cordialidade."),),
        **mudancas,
    )


def test_juiz_reprova_o_turno_e_o_critico_reprova(tmp_path: Path) -> None:
    agente = FakeLLM([_texto("ok")] * 3)
    juiz = FakeLLM([_juiz(IDS_CONTROLE, False)] + [_juiz(["cordial"], False)] * 3)
    fabrica = Fabrica({SONNET: agente, JUIZ: juiz})
    assert _rodar(REAL, [_com_rubrica()], fabrica, tmp_path) == 1
    (c,) = _relatorio(tmp_path)["casos"]
    assert c["tentativas"] == [False, False, False]
    # o controle negativo roda primeiro; depois uma avaliacao por tentativa
    assert len(juiz.chamadas) == 4


def test_juiz_aprova_e_o_caso_passa(tmp_path: Path) -> None:
    agente = FakeLLM([_texto("ok")] * 3)
    juiz = FakeLLM([_juiz(IDS_CONTROLE, False)] + [_juiz(["cordial"], True)] * 3)
    fabrica = Fabrica({SONNET: agente, JUIZ: juiz})
    assert _rodar(REAL, [_com_rubrica()], fabrica, tmp_path) == 0
    assert _relatorio(tmp_path)["casos"][0]["tentativas"] == [True, True, True]


def test_controle_negativo_aprovado_sai_1_e_o_juiz_nao_vale(tmp_path: Path) -> None:
    agente = FakeLLM([_texto("ok")] * 3)
    juiz = FakeLLM([_juiz(IDS_CONTROLE, True)])  # juiz frouxo: aprova a resposta ruim
    fabrica = Fabrica({SONNET: agente, JUIZ: juiz})
    assert _rodar(REAL, [_com_rubrica()], fabrica, tmp_path) == 1
    assert len(juiz.chamadas) == 1  # so o controle: os vereditos dele nao valem
    dados = _relatorio(tmp_path)
    assert dados["controle_negativo"]["reprovou"] is False
    assert dados["casos"][0]["tentativas"] == [True, True, True]  # so as checagens de codigo


def test_juiz_indisponivel_no_controle_nao_reprova(tmp_path: Path) -> None:
    agente = FakeLLM([_texto("ok")] * 3)
    juiz = FakeLLM([RespostaRoteirizada(erro=ErroLLM("fora do ar"))])
    fabrica = Fabrica({SONNET: agente, JUIZ: juiz})
    assert _rodar(REAL, [_com_rubrica()], fabrica, tmp_path) == 0
    md = next(tmp_path.glob("*.md")).read_text(encoding="utf-8")
    assert "juiz" in md.lower() and "indispon" in md.lower()


def test_juiz_ilegivel_na_tentativa_nao_reprova(tmp_path: Path) -> None:
    agente = FakeLLM([_texto("ok")] * 3)
    ilegivel = RespostaRoteirizada(texto="nao e json", uso=UsoTokens(JUIZ, 100, 10, 0, 0))
    juiz = FakeLLM([_juiz(IDS_CONTROLE, False)] + [ilegivel] * 6)
    fabrica = Fabrica({SONNET: agente, JUIZ: juiz})
    assert _rodar(REAL, [_com_rubrica()], fabrica, tmp_path) == 0
    assert _relatorio(tmp_path)["casos"][0]["tentativas"] == [True, True, True]


def test_caso_sem_rubrica_nao_chama_o_juiz(tmp_path: Path) -> None:
    agente = FakeLLM([_texto("ok")] * 3)
    juiz = FakeLLM([])
    fabrica = Fabrica({SONNET: agente, JUIZ: juiz})
    assert _rodar(REAL, [_critico()], fabrica, tmp_path) == 0
    assert juiz.chamadas == []  # nem o controle negativo: ninguem usa o juiz


def test_codigo_que_falhou_nao_gasta_juiz(tmp_path: Path) -> None:
    agente = FakeLLM([_texto("ruim")] * 3)
    juiz = FakeLLM([_juiz(IDS_CONTROLE, False)])
    caso = _com_rubrica(checagens=(ChecagemTurno("sem_frases_proibidas", {"padroes": ["ruim"]}),))
    fabrica = Fabrica({SONNET: agente, JUIZ: juiz})
    assert _rodar(REAL, [caso], fabrica, tmp_path) == 1
    assert len(juiz.chamadas) == 1  # so o controle negativo


# --- fumaca no modo real ---------------------------------------------------------------------


def test_fumaca_cai_para_uma_tentativa_antes_de_estourar_o_teto(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    casos = [_critico()]
    comuns = dict(modelo=SONNET, modelo_cliente=HAIKU, modelo_juiz=JUIZ)
    cenarios = cenarios_da_fumaca()
    k3 = estimar_rodada(casos, cenarios, repeticoes=3, repeticoes_fumaca=3, **comuns).total
    k1 = estimar_rodada(casos, cenarios, repeticoes=3, repeticoes_fumaca=1, **comuns).total
    assert k1 < k3
    teto = (k1 + k3) / 2  # cabe com 1 tentativa de fumaca, nao com 3
    argv = ["--modo", "real", *MODELOS, "--teto-us", str(teto)]
    codigo = _rodar(argv, casos, Fabrica(), tmp_path)  # sem --confirmo-custo: so planeja
    saida = capsys.readouterr().out
    assert codigo == 3
    assert "fumaça" in saida.lower() and "1 tentativa" in saida


def test_fumaca_que_nao_cabe_nem_com_uma_tentativa_sai_4(tmp_path: Path) -> None:
    argv = ["--modo", "real", *MODELOS, "--teto-us", "0.01", "--confirmo-custo"]
    fabrica = Fabrica()
    assert _rodar(argv, [_critico()], fabrica, tmp_path) == 4
    assert fabrica.modelos == []


# --- uso invalido --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "extra",
    [
        ["--casos", "nao_existe"],
        ["--repeticoes", "0"],
        ["--linha-de-base", "/tmp/nao-existe-xyz.json"],
        ["--modelo", "modelo-sem-preco"],
    ],
)
def test_uso_invalido_sai_2(tmp_path: Path, extra: list[str]) -> None:
    argv = ["--modo", "real", *MODELOS, "--confirmo-custo", "--sem-fumaca", *extra]
    fabrica = Fabrica()
    try:
        codigo = _rodar(argv, [_critico()], fabrica, tmp_path)
    except SystemExit as exc:  # argparse
        codigo = int(exc.code or 0)
    assert codigo == 2
    assert fabrica.modelos == []


def test_casos_filtra_por_id(tmp_path: Path) -> None:
    args = ["--modo", "fake", "--sem-fumaca", "--casos", "b", "--saida", str(tmp_path)]
    casos = [caso_basico(id="a"), caso_basico(id="b")]
    assert main(args, fabrica_llm=_proibida, casos=casos) == 0
    assert [c["id"] for c in _relatorio(tmp_path)["casos"]] == ["b"]


# --- o runner por dentro ---------------------------------------------------------------------


async def test_fumaca_real_usa_o_agente_e_o_cliente_simulado() -> None:
    cenario = cenario_so_oi()
    uso_cliente = UsoTokens(HAIKU, 500, 20, 0, 0)
    cliente = FakeLLM([RespostaRoteirizada(texto="[FIM]", uso=uso_cliente, modelo=HAIKU)])
    agente = FakeLLM(
        [
            RespostaRoteirizada(
                texto="Oi, tudo bem! Qual iPhone você está procurando?",
                uso=UsoTokens(SONNET, 1_000, 100, 0, 0),
                modelo=SONNET,
            )
        ]
    )
    rodada = await rodar_rodada(
        [], [cenario], repeticoes=1, llm_agente=agente, llm_cliente=cliente, teto_usd=Decimal("1")
    )
    (item,) = rodada.itens
    assert item.id == "fumaca:so_oi" and item.tipo == "fumaca" and item.resultados == [True]
    (t,) = item.tentativas
    assert t.uso_cliente == uso_cliente and t.uso_agente.entrada == 1_000
    assert t.custo > 0 and rodada.gasto == t.custo


def test_rubrica_sem_rapport_so_vale_com_perfil_que_desliga_o_rapport() -> None:
    rapport = Criterio("rapport", "espelha o cliente")
    sem = Criterio("rapport", "NAO espelha o cliente")
    outro = Criterio("outro", "x")
    caso = caso_basico(rubrica=(rapport, outro), rubrica_sem_rapport=(sem,))
    com_rapport = perfil_de_dict({"tom": "descontraido", "rapport": True})
    sem_rapport = perfil_de_dict({"tom": "formal", "rapport": False})
    assert rubrica_do_caso(caso, None) == (rapport, outro)
    assert rubrica_do_caso(caso, com_rapport) == (rapport, outro)
    assert rubrica_do_caso(caso, sem_rapport) == (sem, outro)


async def test_fumaca_com_o_provedor_fora_do_ar_e_falha_nossa() -> None:
    cenario = cenario_so_oi()
    agente = FakeLLM([RespostaRoteirizada(erro=ErroLLM("fora do ar"))])
    cliente = FakeLLM([RespostaRoteirizada(texto="[FIM]")])
    rodada = await rodar_rodada([], [cenario], repeticoes=1, llm_agente=agente, llm_cliente=cliente)
    (item,) = rodada.itens
    assert item.resultados == [None] and item.situacao.value == "nao_executado"
    assert codigo_de_saida(rodada) == 0 and rodada.avisos


def test_nome_do_relatorio_mantem_o_modelo_com_ponto(tmp_path: Path) -> None:
    """Revisao da EQ-222 (2026-12-14): `with_suffix` tratava o ".1-mini" de `gpt-4.1-mini` como
    extensao e gravava `...-passo-real-gpt-4.md`/`.json`, cortando o nome do modelo."""
    md, js = arquivos_do_relatorio(tmp_path, "2026-12-14", "real", "gpt-4.1-mini")
    assert md == tmp_path / "2026-12-14-passo-real-gpt-4.1-mini.md"
    assert js == tmp_path / "2026-12-14-passo-real-gpt-4.1-mini.json"
