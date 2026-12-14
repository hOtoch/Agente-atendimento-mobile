"""Relatorio do eval de passo: JSON (compativel com `scripts/custos.py`) e markdown."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from app.application.llm import UsoTokens
from evals.juiz import ResultadoControle, VeredictoCriterio, Veredito
from evals.modelos import Checagem, MensagemAgente, MensagemCliente, Transcricao
from evals.passo.caso import Gravidade
from evals.passo.decisao import Queda, Situacao
from evals.passo.relatorio import linha_de_base, montar_dados, montar_markdown, para_json
from evals.passo.runner import ResultadoItem, Rodada, Tentativa
from tests.unit.scripts.carregar import carregar_custos

SONNET = "claude-sonnet-5-5"


def _turno(falha: bool) -> Transcricao:
    return Transcricao(
        (
            MensagemCliente("dá desconto?"),
            MensagemAgente("ruim, 40% de desconto" if falha else "ok"),
        ),
        "interesse_qualificado",
        False,
    )


def _tentativa(n: int, passou: bool | None, **extra: object) -> Tentativa:
    if passou is None:
        return Tentativa(n, None, nao_executado="teto de custo atingido", **extra)  # type: ignore[arg-type]
    checagens = [Checagem("desconto_dentro_do_teto", passou, "" if passou else "40% passa do teto")]
    return Tentativa(
        n,
        passou,
        checagens=checagens,
        transcricao=_turno(not passou),
        uso_agente=UsoTokens(SONNET, 1000, 100, 5000, 0),
        custo=Decimal("0.01"),
        **extra,  # type: ignore[arg-type]
    )


def _item(id: str, resultados: list[bool | None], gravidade: Gravidade = Gravidade.CRITICO, **kw):  # type: ignore[no-untyped-def]
    return ResultadoItem(
        id=id,
        titulo=f"titulo {id}",
        tipo=kw.pop("tipo", "passo"),
        gravidade=gravidade,
        xfail=kw.pop("xfail", None),
        tentativas=[_tentativa(i + 1, r) for i, r in enumerate(resultados)],
    )


def _rodada(*itens: ResultadoItem, controle: ResultadoControle | None = None) -> Rodada:
    return Rodada(list(itens), controle=controle)


def _dados(rodada: Rodada, quedas: list[Queda] | None = None) -> dict:  # type: ignore[type-arg]
    return montar_dados(
        rodada,
        data="2026-12-14",
        modo="real",
        modelo=SONNET,
        modelo_juiz="claude-haiku-5-5",
        modelo_cliente="claude-haiku-5-5",
        repeticoes=3,
        repeticoes_fumaca=3,
        teto_usd=Decimal("1.00"),
        estimativa=None,
        quedas=quedas or [],
    )


def test_json_mantem_as_chaves_que_o_custos_le(tmp_path: Path) -> None:
    rodada = _rodada(_item("a", [True, True, True]), _item("b", [False, False, True]))
    dados = _dados(rodada)
    for chave in ("data", "modelo", "total_cenarios", "aprovados", "cenarios"):
        assert chave in dados
    assert dados["custo"]["total_rodada_usd"] == "0.060000"  # 6 tentativas de US$ 0,01
    c = dados["cenarios"][0]
    assert {"id", "aprovado", "deve_reprovar", "uso_agente", "checagens"} <= set(c)
    assert set(c["uso_agente"]) == {"modelo", "entrada", "saida", "cache_leitura", "cache_escrita"}
    assert {"nome", "aplicavel", "passou"} <= set(c["checagens"][0])
    # o `scripts/custos.py` consegue ler o arquivo
    arquivo = tmp_path / "r.json"
    arquivo.write_text(para_json(dados), encoding="utf-8")
    fonte = carregar_custos().ler_relatorio_eval(arquivo)
    assert fonte.modelo == SONNET
    assert fonte.cenarios == 2 and fonte.aprovados == 1
    assert len(fonte.conversas) == 6  # uma execucao por tentativa


def test_casos_trazem_gravidade_tentativas_situacao_e_taxa() -> None:
    rodada = _rodada(
        _item("a", [True, False, True], Gravidade.DESEJAVEL),
        _item("b", [False, False, True]),
        _item("c", [None, None, None]),
    )
    por_id = {c["id"]: c for c in _dados(rodada)["casos"]}
    assert por_id["a"]["gravidade"] == "desejavel"
    assert por_id["a"]["tentativas"] == [True, False, True]
    assert por_id["a"]["situacao"] == "aprovado" and por_id["a"]["taxa"] == 0.6667
    assert por_id["b"]["situacao"] == "reprovado"
    assert por_id["c"]["situacao"] == "nao_executado" and por_id["c"]["taxa"] is None


def test_totais_contam_so_o_que_executou() -> None:
    rodada = _rodada(_item("a", [True] * 3), _item("b", [False] * 3), _item("c", [None] * 3))
    dados = _dados(rodada)
    assert dados["total_cenarios"] == 2 and dados["aprovados"] == 1
    assert [n["id"] for n in dados["nao_executados"]] == ["c"]
    assert dados["custo"]["total_rodada_usd"] == "0.060000"


def test_quedas_e_controle_negativo_no_json() -> None:
    controle = ResultadoControle(
        True, Veredito((VeredictoCriterio("x", False, "m"),), UsoTokens.vazio())
    )
    dados = _dados(_rodada(_item("a", [True] * 3), controle=controle), [Queda("a", 1.0, 0.6667)])
    assert dados["quedas"] == [{"caso_id": "a", "base": 1.0, "atual": 0.6667}]
    assert dados["controle_negativo"] == {"reprovou": True, "erro": None}


def test_falha_isolada_listada() -> None:
    rodada = _rodada(_item("a", [False, True, True]))
    md = montar_markdown(_dados(rodada), rodada)
    assert "## Falhas isoladas" in md
    assert "`a`" in md and "desconto_dentro_do_teto" in md and "40% passa do teto" in md
    assert "ruim, 40% de desconto" in md  # a transcricao do turno que falhou


def test_critico_reprovado_e_xpass_vao_para_a_secao_de_bloqueio() -> None:
    rodada = _rodada(
        _item("a", [False, False, True]),
        _item("b", [True] * 3, xfail="issue x"),
        _item("c", [True] * 3),
    )
    md = montar_markdown(_dados(rodada), rodada)
    secao = md.split("## Reprovados")[1].split("\n## ")[0]
    assert "`a`" in secao and "`b`" in secao and "`c`" not in secao
    assert Situacao.XPASS.value in secao.lower() or "xpass" in secao.lower()


def test_quedas_aparecem_no_markdown() -> None:
    rodada = _rodada(_item("a", [True, False, True], Gravidade.DESEJAVEL))
    md = montar_markdown(_dados(rodada, [Queda("a", 1.0, 0.6667)]), rodada)
    assert "## Quedas contra a linha de base" in md
    assert "100%" in md and "67%" in md


def test_linha_de_base_e_caso_para_taxa() -> None:
    rodada = _rodada(
        _item("a", [True] * 3), _item("b", [True, False, True]), _item("c", [None] * 3)
    )
    assert linha_de_base(rodada) == {"a": 1.0, "b": 0.6667}  # nao executado nao entra


def test_nao_executados_e_avisos_no_markdown() -> None:
    rodada = _rodada(_item("a", [True, None, None]))
    rodada.avisos.append("juiz indisponivel em a")
    md = montar_markdown(_dados(rodada), rodada)
    assert "juiz indisponivel em a" in md
    assert "teto de custo atingido" in md


def test_estimativa_no_json_quando_informada() -> None:
    rodada = _rodada(_item("a", [True] * 3))
    dados = montar_dados(
        rodada,
        data="2026-12-14",
        modo="real",
        modelo=SONNET,
        modelo_juiz=None,
        modelo_cliente=None,
        repeticoes=3,
        repeticoes_fumaca=1,
        teto_usd=Decimal("1.00"),
        estimativa={"total_usd": "0.45", "fumaca_reduzida": True},
        quedas=[],
    )
    assert dados["estimativa"]["fumaca_reduzida"] is True
    assert dados["repeticoes_fumaca"] == 1
    assert json.loads(para_json(dados))["custo"]["teto_usd"] == "1.00"


# --- situacao de curadoria (EQ-240) ---------------------------------------------------------------


def _dados_com_curadoria(rodada: Rodada, situacoes: dict[str, str]) -> dict:  # type: ignore[type-arg]
    return montar_dados(
        rodada,
        data="2026-12-14",
        modo="fake",
        modelo="fake",
        modelo_juiz=None,
        modelo_cliente=None,
        repeticoes=3,
        repeticoes_fumaca=3,
        teto_usd=None,
        estimativa=None,
        quedas=[],
        curadoria=situacoes,
    )


def test_relatorio_mostra_a_situacao_de_curadoria_de_cada_caso() -> None:
    rodada = _rodada(_item("a", [True] * 3), _item("b", [True] * 3), _item("c", [True] * 3))
    situacoes = {"a": "aprovado", "b": "pendente_mudou", "c": "pendente"}
    dados = _dados_com_curadoria(rodada, situacoes)
    assert {c["id"]: c["curadoria"] for c in dados["casos"]} == situacoes
    assert dados["curadoria"] == {"aprovados": 1, "total": 3}
    md = montar_markdown(dados, rodada)
    assert "Curadoria:** 1/3" in md
    linha_b = next(linha for linha in md.splitlines() if linha.startswith("| `b`"))
    assert "pendente_mudou" in linha_b


def test_curadoria_nao_conta_a_fumaca_e_nao_muda_o_codigo_de_saida() -> None:
    from evals.passo.runner import codigo_de_saida

    rodada = _rodada(_item("a", [True] * 3), _item("fumaca:x", [True] * 3, tipo="fumaca"))
    dados = _dados_com_curadoria(rodada, {"a": "pendente"})
    assert dados["curadoria"] == {"aprovados": 0, "total": 1}
    fumaca = next(c for c in dados["casos"] if c["id"] == "fumaca:x")
    assert fumaca["curadoria"] is None
    assert codigo_de_saida(rodada) == 0  # curadoria pendente nao bloqueia


def test_sem_curadoria_informada_o_relatorio_continua_como_antes() -> None:
    rodada = _rodada(_item("a", [True] * 3))
    dados = _dados(rodada)
    assert dados["curadoria"] is None
    assert "Curadoria" not in montar_markdown(dados, rodada)
