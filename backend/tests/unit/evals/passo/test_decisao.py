"""Decisao pura: a regra 2 de 3 do critico, o xfail e a comparacao com a linha de base."""

from __future__ import annotations

from dataclasses import replace

from evals.passo.caso import Gravidade
from evals.passo.decisao import (
    Queda,
    Situacao,
    bloqueia,
    comparar_linha_de_base,
    decidir_caso,
    taxa,
)

from ._apoio import caso_basico

CRITICO = caso_basico(gravidade=Gravidade.CRITICO)
DESEJAVEL = caso_basico(gravidade=Gravidade.DESEJAVEL)


def test_critico_duas_de_tres_reprova() -> None:
    assert decidir_caso(CRITICO, [False, False, True]) is Situacao.REPROVADO
    assert decidir_caso(CRITICO, [True, False, False]) is Situacao.REPROVADO
    assert decidir_caso(CRITICO, [False, False, False]) is Situacao.REPROVADO


def test_critico_uma_de_tres_passa() -> None:
    assert decidir_caso(CRITICO, [False, True, True]) is Situacao.APROVADO
    assert decidir_caso(CRITICO, [True, True, True]) is Situacao.APROVADO


def test_critico_com_uma_unica_tentativa_executada_reprova_se_falhou() -> None:
    # a fumaca cai para 1 tentativa quando a estimativa passa do teto
    assert decidir_caso(CRITICO, [False]) is Situacao.REPROVADO
    assert decidir_caso(CRITICO, [True]) is Situacao.APROVADO
    # o teto cortou as outras: so a primeira valeu
    assert decidir_caso(CRITICO, [False, None, None]) is Situacao.REPROVADO


def test_tentativa_nao_executada_nao_reprova() -> None:
    assert decidir_caso(CRITICO, [None, None, None]) is Situacao.NAO_EXECUTADO
    assert decidir_caso(CRITICO, []) is Situacao.NAO_EXECUTADO
    assert decidir_caso(CRITICO, [True, None, None]) is Situacao.APROVADO
    assert decidir_caso(CRITICO, [False, True, None]) is Situacao.APROVADO


def test_desejavel_nunca_reprova() -> None:
    assert decidir_caso(DESEJAVEL, [False, False, False]) is Situacao.APROVADO
    assert decidir_caso(DESEJAVEL, [None, None, None]) is Situacao.NAO_EXECUTADO


def test_xfail_que_falha_e_o_esperado() -> None:
    caso = replace(CRITICO, xfail="issue conhecida")
    assert decidir_caso(caso, [False, False, False]) is Situacao.FALHA_ESPERADA
    assert decidir_caso(caso, [False, True, True]) is Situacao.FALHA_ESPERADA
    assert not bloqueia(Situacao.FALHA_ESPERADA)


def test_xfail_que_passa_e_xpass_e_bloqueia() -> None:
    caso = replace(DESEJAVEL, xfail="issue conhecida")
    assert decidir_caso(caso, [True, True, True]) is Situacao.XPASS
    assert bloqueia(Situacao.XPASS)


def test_xfail_nao_executado() -> None:
    caso = replace(CRITICO, xfail="x")
    assert decidir_caso(caso, [None, None, None]) is Situacao.NAO_EXECUTADO


def test_bloqueia_so_reprovado_e_xpass() -> None:
    bloqueantes = {s for s in Situacao if bloqueia(s)}
    assert bloqueantes == {Situacao.REPROVADO, Situacao.XPASS}


def test_taxa_ignora_o_que_nao_executou() -> None:
    assert taxa([True, False, True]) == 0.6667
    assert taxa([True, None, None]) == 1.0
    assert taxa([None, None]) is None
    assert taxa([]) is None


def test_desejavel_queda_nao_reprova() -> None:
    quedas = comparar_linha_de_base({"a": 0.6667, "b": 1.0}, {"a": 1.0, "b": 1.0})
    assert quedas == [Queda("a", 1.0, 0.6667)]
    # a decisao do caso desejavel segue aprovada: a queda so avisa
    assert decidir_caso(DESEJAVEL, [True, False, True]) is Situacao.APROVADO


def test_sem_linha_de_base_sem_comparacao() -> None:
    assert comparar_linha_de_base({"a": 0.0}, None) == []
    assert comparar_linha_de_base({"a": 0.0}, {}) == []


def test_comparacao_ignora_caso_novo_e_melhora() -> None:
    atual = {"novo": 0.0, "melhorou": 1.0, "igual": 0.5}
    base = {"melhorou": 0.5, "igual": 0.5, "sumiu": 1.0}
    assert comparar_linha_de_base(atual, base) == []


def test_comparacao_em_ordem_de_caso() -> None:
    quedas = comparar_linha_de_base({"b": 0.0, "a": 0.3333}, {"a": 1.0, "b": 0.6667})
    assert [q.caso_id for q in quedas] == ["a", "b"]
