"""Provedores reais do eval de passo: a chave que falta e o reexport pelo runner."""

from __future__ import annotations

import pytest

from evals.passo import llm, runner


def test_o_runner_reexporta_o_que_o_teste_do_perfil_importa_dele() -> None:
    assert runner.ChaveAusente is llm.ChaveAusente
    assert runner.FabricaLLM is llm.FabricaLLM
    assert runner.fabrica_real is llm.fabrica_real


@pytest.mark.parametrize(
    ("provedor", "anthropic", "openai", "esperado"),
    [
        ("anthropic", None, "x", "ANTHROPIC_API_KEY"),
        ("anthropic", "x", None, None),
        ("openai", "x", None, "OPENAI_API_KEY"),
        ("openai", None, "x", None),
    ],
)
def test_chave_faltando_do_provedor_configurado(
    provedor: str, anthropic: str | None, openai: str | None, esperado: str | None
) -> None:
    achado = llm.chave_faltando(provedor, anthropic_api_key=anthropic, openai_api_key=openai)
    assert achado == esperado
