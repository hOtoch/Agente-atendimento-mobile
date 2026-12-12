"""Casos de uso das regras da equipe (spec 033): a loja le; so o admin cria, edita e apaga."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.application.config.modelos import LojaNaoEncontrada
from app.application.regras_equipe import CasosRegrasEquipe, RegraNaoEncontrada
from app.domain.apontamentos import (
    LIMITE_REGRAS,
    TAMANHO_MAX_REGRA,
    ApontamentoInvalido,
    LimiteDeRegras,
)
from tests.unit.application.memoria_apontamentos import LojasEmMemoria, RegrasEmMemoria

LOJA = uuid4()
OUTRA = uuid4()
EQUIPE = uuid4()


@pytest.fixture
def regras() -> RegrasEmMemoria:
    return RegrasEmMemoria()


@pytest.fixture
def casos(regras: RegrasEmMemoria) -> CasosRegrasEquipe:
    return CasosRegrasEquipe(regras, LojasEmMemoria(LOJA, OUTRA))


async def test_criar_e_listar_na_ordem_de_criacao(casos: CasosRegrasEquipe) -> None:
    a = await casos.criar(LOJA, "  Primeira regra.  ", EQUIPE)
    b = await casos.criar(LOJA, "Segunda regra.", EQUIPE)

    assert a.texto == "Primeira regra." and a.criado_por == EQUIPE
    assert [r.id for r in await casos.listar(LOJA)] == [a.id, b.id]


async def test_a_loja_le_so_as_proprias_regras(casos: CasosRegrasEquipe) -> None:
    await casos.criar(LOJA, "Da loja.", EQUIPE)
    await casos.criar(OUTRA, "De outra.", EQUIPE)
    assert [r.texto for r in await casos.listar_para_a_loja(LOJA)] == ["Da loja."]


async def test_regra_vazia_ou_longa_demais(casos: CasosRegrasEquipe) -> None:
    with pytest.raises(ApontamentoInvalido) as vazia:
        await casos.criar(LOJA, "   ", EQUIPE)
    assert vazia.value.campo == "regra"
    await casos.criar(LOJA, "x" * TAMANHO_MAX_REGRA, EQUIPE)  # no limite pode
    with pytest.raises(ApontamentoInvalido) as longa:
        await casos.criar(LOJA, "x" * (TAMANHO_MAX_REGRA + 1), EQUIPE)
    assert longa.value.campo == "regra"


async def test_limite_de_regras_por_loja(casos: CasosRegrasEquipe, regras: RegrasEmMemoria) -> None:
    for i in range(LIMITE_REGRAS):
        await casos.criar(LOJA, f"regra {i}", EQUIPE)
    with pytest.raises(LimiteDeRegras):
        await casos.criar(LOJA, "a 31a", EQUIPE)
    assert await regras.contar(LOJA) == LIMITE_REGRAS
    await casos.criar(OUTRA, "outra loja tem o seu limite", EQUIPE)


async def test_criar_serializa_a_loja(casos: CasosRegrasEquipe, regras: RegrasEmMemoria) -> None:
    await casos.criar(LOJA, "uma", EQUIPE)
    assert regras.travadas == [LOJA]


async def test_loja_inexistente(casos: CasosRegrasEquipe) -> None:
    with pytest.raises(LojaNaoEncontrada):
        await casos.criar(uuid4(), "regra", EQUIPE)
    with pytest.raises(LojaNaoEncontrada):
        await casos.listar(uuid4())


async def test_editar_troca_o_texto(casos: CasosRegrasEquipe) -> None:
    regra = await casos.criar(LOJA, "antiga", EQUIPE)
    nova = await casos.editar(LOJA, regra.id, " nova ")
    assert nova.texto == "nova"


async def test_editar_com_texto_invalido(casos: CasosRegrasEquipe) -> None:
    regra = await casos.criar(LOJA, "antiga", EQUIPE)
    with pytest.raises(ApontamentoInvalido):
        await casos.editar(LOJA, regra.id, "x" * 301)
    assert (await casos.listar(LOJA))[0].texto == "antiga"


async def test_editar_e_apagar_de_outra_loja_ou_inexistente(casos: CasosRegrasEquipe) -> None:
    regra = await casos.criar(LOJA, "da loja", EQUIPE)
    with pytest.raises(RegraNaoEncontrada):
        await casos.editar(OUTRA, regra.id, "x")
    with pytest.raises(RegraNaoEncontrada):
        await casos.apagar(OUTRA, regra.id)
    with pytest.raises(RegraNaoEncontrada):
        await casos.apagar(LOJA, uuid4())
    assert len(await casos.listar(LOJA)) == 1


async def test_apagar_libera_espaco_no_limite(casos: CasosRegrasEquipe) -> None:
    primeira = await casos.criar(LOJA, "0", EQUIPE)
    for i in range(1, LIMITE_REGRAS):
        await casos.criar(LOJA, str(i), EQUIPE)
    await casos.apagar(LOJA, primeira.id)
    await casos.criar(LOJA, "cabe de novo", EQUIPE)
