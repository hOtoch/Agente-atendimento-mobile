"""Apontamentos da loja e regras da equipe (spec 033): validacao e transicoes. Pura."""

from __future__ import annotations

import pytest

from app.domain.apontamentos import (
    LIMITE_REGRAS,
    TAMANHO_MAX_CORRECAO,
    TAMANHO_MAX_MOTIVO,
    TAMANHO_MAX_NOTA,
    TAMANHO_MAX_REGRA,
    ApontamentoInvalido,
    ApontamentoTravado,
    LimiteDeRegras,
    OrigemApontamento,
    SituacaoApontamento,
    conferir_limite_regras,
    conferir_pendente,
    decidir,
    pode_editar,
    validar_apontamento,
    validar_regra,
)

DECIDIDAS = (
    SituacaoApontamento.VIROU_REGRA,
    SituacaoApontamento.NAO_E_ERRO,
    SituacaoApontamento.RESOLVIDO,
)


def test_valores_dos_enums_sao_os_do_banco() -> None:
    assert {s.value for s in SituacaoApontamento} == {
        "pendente",
        "virou_regra",
        "nao_e_erro",
        "resolvido",
    }
    assert {o.value for o in OrigemApontamento} == {"conversa", "simulador"}


def test_limites_da_spec() -> None:
    assert (TAMANHO_MAX_CORRECAO, TAMANHO_MAX_MOTIVO, TAMANHO_MAX_NOTA) == (2000, 1000, 1000)
    assert (LIMITE_REGRAS, TAMANHO_MAX_REGRA) == (30, 300)


class TestValidarApontamento:
    def test_corta_espacos(self) -> None:
        assert validar_apontamento("  Só temos o 14.  ", "  não há o 15  ") == (
            "Só temos o 14.",
            "não há o 15",
        )

    @pytest.mark.parametrize("correcao", ["", "   ", "\n\t "])
    def test_correcao_obrigatoria(self, correcao: str) -> None:
        with pytest.raises(ApontamentoInvalido) as erro:
            validar_apontamento(correcao, None)
        assert erro.value.campo == "correcao"
        assert erro.value.mensagem == "Escreva a resposta certa"

    @pytest.mark.parametrize("motivo", [None, "", "   "])
    def test_motivo_opcional_vira_none(self, motivo: str | None) -> None:
        assert validar_apontamento("Certo", motivo) == ("Certo", None)

    def test_correcao_no_limite_passa_e_acima_nao(self) -> None:
        assert validar_apontamento("a" * TAMANHO_MAX_CORRECAO, None)[0] == "a" * 2000
        with pytest.raises(ApontamentoInvalido) as erro:
            validar_apontamento("a" * (TAMANHO_MAX_CORRECAO + 1), None)
        assert erro.value.campo == "correcao"

    def test_o_limite_vale_depois_de_cortar_os_espacos(self) -> None:
        assert validar_apontamento(" " + "a" * TAMANHO_MAX_CORRECAO + " ", None)[0]

    def test_motivo_no_limite_passa_e_acima_nao(self) -> None:
        assert validar_apontamento("x", "m" * TAMANHO_MAX_MOTIVO)[1] == "m" * 1000
        with pytest.raises(ApontamentoInvalido) as erro:
            validar_apontamento("x", "m" * (TAMANHO_MAX_MOTIVO + 1))
        assert erro.value.campo == "motivo"


class TestRegra:
    def test_corta_espacos(self) -> None:
        assert validar_regra("  Nunca ofereça modelo sem estoque.  ") == (
            "Nunca ofereça modelo sem estoque."
        )

    @pytest.mark.parametrize("texto", ["", "  ", "\n"])
    def test_regra_vazia(self, texto: str) -> None:
        with pytest.raises(ApontamentoInvalido) as erro:
            validar_regra(texto)
        assert erro.value.campo == "regra"

    def test_regra_longa(self) -> None:
        assert validar_regra("r" * TAMANHO_MAX_REGRA) == "r" * 300
        with pytest.raises(ApontamentoInvalido) as erro:
            validar_regra("r" * (TAMANHO_MAX_REGRA + 1))
        assert erro.value.campo == "regra"
        assert "300" in erro.value.mensagem

    def test_limite_regras(self) -> None:
        conferir_limite_regras(0)
        conferir_limite_regras(LIMITE_REGRAS - 1)
        with pytest.raises(LimiteDeRegras):
            conferir_limite_regras(LIMITE_REGRAS)
        with pytest.raises(LimiteDeRegras):
            conferir_limite_regras(LIMITE_REGRAS + 5)


class TestSituacao:
    def test_pode_editar(self) -> None:
        assert pode_editar(SituacaoApontamento.PENDENTE)
        for decidida in DECIDIDAS:
            assert not pode_editar(decidida)

    def test_conferir_pendente(self) -> None:
        conferir_pendente(SituacaoApontamento.PENDENTE)
        for decidida in DECIDIDAS:
            with pytest.raises(ApontamentoTravado):
                conferir_pendente(decidida)

    @pytest.mark.parametrize("nova", DECIDIDAS)
    def test_decidir_a_partir_de_pendente(self, nova: SituacaoApontamento) -> None:
        assert decidir(SituacaoApontamento.PENDENTE, nova, "  Já corrigimos.  ") == (
            nova,
            "Já corrigimos.",
        )

    @pytest.mark.parametrize("atual", DECIDIDAS)
    def test_decidir_fora_de_pendente_trava(self, atual: SituacaoApontamento) -> None:
        with pytest.raises(ApontamentoTravado):
            decidir(atual, SituacaoApontamento.NAO_E_ERRO, "x")

    def test_nao_decide_de_volta_para_pendente(self) -> None:
        with pytest.raises(ApontamentoInvalido) as erro:
            decidir(SituacaoApontamento.PENDENTE, SituacaoApontamento.PENDENTE, "x")
        assert erro.value.campo == "situacao"

    @pytest.mark.parametrize("nota", [None, "", "  "])
    def test_nota_opcional_vira_none(self, nota: str | None) -> None:
        assert decidir(SituacaoApontamento.PENDENTE, SituacaoApontamento.RESOLVIDO, nota) == (
            SituacaoApontamento.RESOLVIDO,
            None,
        )

    def test_nota_longa(self) -> None:
        pendente = SituacaoApontamento.PENDENTE
        assert decidir(pendente, SituacaoApontamento.NAO_E_ERRO, "n" * TAMANHO_MAX_NOTA)[1]
        with pytest.raises(ApontamentoInvalido) as erro:
            decidir(pendente, SituacaoApontamento.NAO_E_ERRO, "n" * (TAMANHO_MAX_NOTA + 1))
        assert erro.value.campo == "nota"
