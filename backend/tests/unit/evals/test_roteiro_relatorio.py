"""Relatorio do roteiro: custo por caso e medio, com agente, cliente simulado e juiz separados."""

from __future__ import annotations

import json
from decimal import Decimal

from app.application.llm import UsoTokens
from evals.conversa import ResultadoCenario
from evals.juiz import ResultadoControle, VeredictoCriterio, Veredito
from evals.modelos import Cenario, Checagem, Transcricao
from evals.roteiro_power.base import Caso, ResultadoCaso
from evals.roteiro_power.relatorio import (
    estimar_roteiro,
    montar_dados,
    montar_markdown,
    para_json,
)

AGENTE = UsoTokens("claude-sonnet-5-5", 100_000, 10_000, 200_000, 40_000)  # US$ 0,42
CLIENTE = UsoTokens("claude-haiku-5-5", 50_000, 5_000, 0, 0)  # US$ 0,0075
JUIZ = UsoTokens("claude-haiku-5-5", 20_000, 2_000, 0, 0)  # US$ 0,003


def _caso(id_: str, xfail: str | None = None) -> Caso:
    cenario = Cenario(id_, id_, "p", "o", ("oi",), max_turnos=4)
    return Caso(id_, id_.upper(), cenario, lambda: [], rubrica=(), xfail=xfail)


def _resultado(
    id_: str,
    *,
    agente: UsoTokens = AGENTE,
    cliente: UsoTokens = CLIENTE,
    juiz: UsoTokens | None = JUIZ,
    passou: bool = True,
    xfail: str | None = None,
) -> ResultadoCaso:
    caso = _caso(id_, xfail)
    execucao = ResultadoCenario(
        cenario=caso.cenario,
        transcricao=Transcricao((), "novo_contato", False),
        checagens=[Checagem("x", passou, "" if passou else "falhou")],
        uso_agente=agente,
        uso_cliente=cliente,
        turnos=3,
    )
    veredito = None
    if juiz is not None:
        veredito = Veredito((VeredictoCriterio("rapport", True, "ok"),), juiz)
    return ResultadoCaso(caso, [execucao], list(execucao.checagens), veredito)


def _dados(resultados: list[ResultadoCaso], **extra: object) -> dict:  # type: ignore[type-arg]
    return montar_dados(
        resultados,
        data="2026-11-30",
        modo="real",
        modelo="claude-sonnet-5-5",
        modelo_cliente="claude-haiku-5-5",
        modelo_juiz="claude-haiku-5-5",
        **extra,  # type: ignore[arg-type]
    )


def test_custo_por_caso_separa_agente_cliente_e_juiz() -> None:
    dados = _dados([_resultado("a")])
    (linha,) = dados["cenarios"]
    assert linha["custo_agente_usd"] == "0.420000"
    assert linha["custo_cliente_usd"] == "0.007500"
    assert linha["custo_juiz_usd"] == "0.003000"
    assert linha["custo_total_usd"] == "0.430500"


def test_custo_medio_por_conversa_e_total_da_rodada() -> None:
    barato = UsoTokens("claude-sonnet-5-5", 100_000, 0, 0, 0)  # US$ 0,20
    dados = _dados([_resultado("a"), _resultado("b", agente=barato, cliente=CLIENTE, juiz=JUIZ)])
    custo = dados["custo"]
    assert custo["por_conversa_agente"]["media"] == "0.310000"  # (0,42 + 0,20) / 2
    assert custo["por_conversa_agente"]["maximo"] == "0.420000"
    assert custo["por_conversa_cliente"]["media"] == "0.007500"
    assert custo["por_conversa_juiz"]["media"] == "0.003000"
    assert custo["por_conversa_total"]["media"] == "0.320500"
    assert Decimal(custo["total_rodada_usd"]) == Decimal("0.6410")


def test_juiz_ausente_nao_conta_custo_de_juiz() -> None:
    dados = _dados([_resultado("a", juiz=None)])
    assert dados["cenarios"][0]["custo_juiz_usd"] == "0.000000"
    assert dados["cenarios"][0]["custo_total_usd"] == "0.427500"


def test_modelo_sem_preco_vira_custo_nulo_e_nao_inventa_valor() -> None:
    sem_preco = UsoTokens("fake", 800, 60, 1_500, 0)
    dados = _dados([_resultado("a", agente=sem_preco, cliente=UsoTokens.vazio(), juiz=None)])
    linha = dados["cenarios"][0]
    assert linha["custo_agente_usd"] is None
    assert linha["custo_total_usd"] is None
    assert dados["custo"]["por_conversa_total"]["media"] is None


def test_aprovacao_conta_so_casos_que_deviam_passar() -> None:
    dados = _dados(
        [
            _resultado("ok"),
            _resultado("falhou", passou=False),
            _resultado("xfail", passou=False, xfail="#105"),
        ]
    )
    assert dados["total_cenarios"] == 3
    assert dados["aprovados"] == 1
    linha_xfail = next(c for c in dados["cenarios"] if c["id"] == "xfail")
    assert linha_xfail["xfail"] == "#105"
    assert linha_xfail["como_esperado"] is True
    assert dados["fora_do_esperado"] == ["falhou"]


def test_casos_nao_executados_ficam_de_fora_dos_cenarios() -> None:
    parado = ResultadoCaso(_caso("parado"), [], [], nao_executado="teto de custo atingido")
    dados = _dados([_resultado("a"), parado])
    assert [c["id"] for c in dados["cenarios"]] == ["a"]
    assert dados["nao_executados"] == [{"id": "parado", "motivo": "teto de custo atingido"}]
    assert "parado" in dados["fora_do_esperado"]


def test_json_continua_legivel_pelo_script_de_custos() -> None:
    """`scripts/custos.py` le `cenarios[].uso_agente` e as chaves de aprovacao do relatorio."""
    dados = json.loads(para_json(_dados([_resultado("a")])))
    (c,) = dados["cenarios"]
    assert set(c["uso_agente"]) == {"modelo", "entrada", "saida", "cache_leitura", "cache_escrita"}
    assert {"data", "modelo", "aprovados", "total_cenarios"} <= set(dados)
    assert {"nome", "passou", "aplicavel"} <= set(c["checagens"][0])


def test_controle_negativo_entra_no_relatorio() -> None:
    controle = ResultadoControle(True, Veredito((VeredictoCriterio("t", False, "viola"),), JUIZ))
    dados = _dados([_resultado("a")], controle=controle)
    assert dados["controle_negativo"] == {"reprovou": True, "erro": None}
    # o custo do controle e do juiz e entra no total da rodada
    assert Decimal(dados["custo"]["total_rodada_usd"]) == Decimal("0.4305") + Decimal("0.003")


def test_markdown_mostra_custo_por_caso_e_medio() -> None:
    resultados = [_resultado("a")]
    texto = montar_markdown(_dados(resultados), resultados)
    assert "Custo por caso" in texto
    assert "`a`" in texto
    assert "0.430500" in texto
    assert "juiz" in texto.lower()
    assert "média" in texto.lower()


def test_estimativa_soma_agente_cliente_e_juiz_por_caso() -> None:
    casos = [_caso("a"), _caso("b")]
    est = estimar_roteiro("claude-sonnet-5-5", "claude-haiku-5-5", "claude-haiku-5-5", casos)
    assert est.agente > est.cliente > 0
    assert est.juiz > 0
    assert est.total == est.agente + est.cliente + est.juiz
    um = estimar_roteiro("claude-sonnet-5-5", "claude-haiku-5-5", "claude-haiku-5-5", casos[:1])
    assert est.total == um.total * 2


def test_estimativa_usa_os_turnos_maximos_de_cada_caso() -> None:
    curto = _caso("curto")
    longo = Caso(
        "longo",
        "LONGO",
        Cenario("longo", "l", "p", "o", ("oi",), max_turnos=8),
        lambda: [],
        rubrica=(),
    )
    a = estimar_roteiro("claude-sonnet-5-5", "claude-haiku-5-5", "claude-haiku-5-5", [curto])
    b = estimar_roteiro("claude-sonnet-5-5", "claude-haiku-5-5", "claude-haiku-5-5", [longo])
    assert b.agente == a.agente * 2
