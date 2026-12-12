"""Garantia dita pela IA contra a cadastrada (spec 029, T5)."""

from __future__ import annotations

import pytest

from app.domain.garantia import (
    CadastroGarantia,
    frase_da_garantia,
    garantia_cadastrada,
    garantia_divergente,
)

SEMINOVO_90 = CadastroGarantia(geral=None, novo="1 ano de fábrica", seminovo="90 dias")
GERAL_90 = CadastroGarantia(geral="90 dias", novo=None, seminovo=None)
SEM_CADASTRO = CadastroGarantia(geral=None, novo=None, seminovo=None)


@pytest.mark.parametrize(
    ("cadastro", "esperado"),
    [
        (CadastroGarantia("90 dias", None, None), True),
        (CadastroGarantia(None, "1 ano", "90 dias"), True),
        (CadastroGarantia(None, "1 ano", None), False),
        (CadastroGarantia(None, None, "90 dias"), False),
        (CadastroGarantia("   ", "", None), False),
        (SEM_CADASTRO, False),
    ],
)
def test_garantia_cadastrada(cadastro: CadastroGarantia, esperado: bool) -> None:
    assert garantia_cadastrada(cadastro) is esperado


@pytest.mark.parametrize(
    "frase",
    [
        "Esse aparelho tem 1 ano de garantia.",
        "A garantia é de 6 meses.",
        "Tem garantia de um ano, tá?",
        "Garantia de 180 dias na loja.",
    ],
)
def test_prazo_diferente_do_cadastrado_diverge(frase: str) -> None:
    assert garantia_divergente(frase, GERAL_90) is True


@pytest.mark.parametrize(
    "frase",
    [
        "A garantia é de 90 dias.",
        "Tem 90 dias de garantia.",
        "A garantia é de 3 meses.",
        "Garantia de noventa dias.",
    ],
)
def test_prazo_igual_ao_cadastrado_fica(frase: str) -> None:
    assert garantia_divergente(frase, GERAL_90) is False


def test_qualquer_campo_do_cadastro_vale() -> None:
    assert garantia_divergente("O novo tem 1 ano de garantia.", SEMINOVO_90) is False
    assert garantia_divergente("O seminovo tem 90 dias de garantia.", SEMINOVO_90) is False
    assert garantia_divergente("Tem 2 anos de garantia.", SEMINOVO_90) is True


def test_1_ano_e_12_meses_sao_o_mesmo_prazo() -> None:
    cadastro = CadastroGarantia(geral="12 meses", novo=None, seminovo=None)
    assert garantia_divergente("Tem 1 ano de garantia.", cadastro) is False


@pytest.mark.parametrize(
    "frase",
    [
        "A bateria dura 1 dia.",
        "Posso separar por 2 dias pra você.",
        "Temos garantia na loja, o vendedor passa os detalhes.",
        "A entrega leva 3 dias.",
        "Esse aparelho tem 1 ano de uso e está impecável.",
    ],
)
def test_frase_sem_prazo_de_garantia_fica(frase: str) -> None:
    assert garantia_divergente(frase, GERAL_90) is False


def test_prazo_longe_da_palavra_garantia_nao_conta() -> None:
    frase = "A garantia cobre defeitos de fábrica e é bem tranquila, e a bateria dura 1 dia."
    assert garantia_divergente(frase, GERAL_90) is False


def test_sem_cadastro_qualquer_prazo_de_garantia_diverge() -> None:
    assert garantia_divergente("Tem 90 dias de garantia.", SEM_CADASTRO) is True
    assert garantia_divergente("A bateria dura 1 dia.", SEM_CADASTRO) is False


def test_cadastro_sem_prazo_numerico_nao_confirma_nenhum_prazo() -> None:
    cadastro = CadastroGarantia(geral="Garantia de fábrica", novo=None, seminovo=None)
    assert garantia_divergente("Tem 1 ano de garantia.", cadastro) is True


def test_frase_da_garantia() -> None:
    assert frase_da_garantia(GERAL_90) == "Garantia: 90 dias."
    assert (
        frase_da_garantia(SEMINOVO_90)
        == "Garantia do novo: 1 ano de fábrica. Garantia do seminovo: 90 dias."
    )
    assert frase_da_garantia(SEM_CADASTRO) is None
