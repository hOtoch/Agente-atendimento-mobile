"""Executor das ferramentas: nova tentativa e transferencia quando a consulta falha (spec 029, T7).

Antes, a falha da consulta virava "Nao consegui ver isso agora, ja te confirmo": uma promessa que
ninguem cumpria. Agora o executor repete a ferramenta uma vez; se falhar de novo, o resultado leva
`transferir: "consulta_falhou"` e a frase do vendedor (o gancho `falha_consulta` transfere).
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pytest

from app.application.agente.contexto import ErroFerramenta
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import (
    CONSULTAS_SEM_EFEITO,
    FERRAMENTAS,
    MSG_CLIENTE_ESTOQUE,
    MSG_CLIENTE_GENERICA,
    CatalogoFerramentas,
)
from app.application.agente.ferramentas._comum import _Saida
from app.application.agente.texto_resposta import FRASE_FALHA, tem_promessa
from app.application.estoque import EstoqueIndisponivel
from tests.unit.application.agente.apoio_ferramentas import criar_ambiente

VAZIO = EstadoAtendimento()
FRASE_VENDEDOR = "Vou pedir pro vendedor confirmar isso pra você, ele já te chama."


class _Catalogo(CatalogoFerramentas):
    def __init__(self, handler: Any, nome: str = "falsa") -> None:
        super().__init__()
        self._handlers[nome] = handler


class _Falha:
    """Handler que falha `vezes` vezes e depois responde."""

    def __init__(self, vezes: int, erro: Exception) -> None:
        self.vezes = vezes
        self.erro = erro
        self.chamadas = 0

    async def __call__(self, entrada: Any, estado: EstadoAtendimento, ctx: Any) -> _Saida:
        self.chamadas += 1
        if self.chamadas <= self.vezes:
            raise self.erro
        return _Saida({"status": "ok"}, estado)


async def _rodar(handler: Any, nome: str = "falsa") -> Any:
    amb = await criar_ambiente()
    return await _Catalogo(handler, nome).executar(nome, {}, VAZIO, amb.ctx)


# So consulta sem efeito colateral e repetida quando a falha e inesperada; `EstoqueIndisponivel`
# repete em qualquer ferramenta.
CONSULTA = "consultar_preco"
COM_EFEITO = "enviar_foto"


def test_conjunto_das_consultas_que_repetem() -> None:
    assert {
        "consultar_estoque",
        "confirmar_item",
        "consultar_preco",
        "recomendar_aparelho",
        "sugerir_upgrade",
    } == CONSULTAS_SEM_EFEITO
    assert {f.definicao.nome for f in FERRAMENTAS} >= CONSULTAS_SEM_EFEITO


@pytest.mark.parametrize("nome", [CONSULTA, COM_EFEITO, "falsa"])
async def test_nova_tentativa_ok_com_estoque_fora(nome: str) -> None:
    handler = _Falha(1, EstoqueIndisponivel("fora"))
    r = await _rodar(handler, nome)
    assert handler.chamadas == 2
    assert not r.erro
    assert r.conteudo == {"status": "ok"}


async def test_nova_tentativa_ok() -> None:
    """Consulta somente leitura que falha de forma inesperada 1 vez e repetida e responde."""
    handler = _Falha(1, RuntimeError("bug"))
    r = await _rodar(handler, CONSULTA)
    assert handler.chamadas == 2
    assert not r.erro
    assert r.conteudo == {"status": "ok"}
    assert "transferir" not in r.conteudo
    assert [e["tipo"] for e in r.eventos] == ["ferramenta"]


@pytest.mark.parametrize(
    ("nome", "erro"),
    [
        (CONSULTA, EstoqueIndisponivel("fora")),
        (COM_EFEITO, EstoqueIndisponivel("fora")),
        (CONSULTA, RuntimeError("bug")),
    ],
)
async def test_duas_falhas_transferem(nome: str, erro: Exception) -> None:
    handler = _Falha(2, erro)
    r = await _rodar(handler, nome)
    assert handler.chamadas == 2  # uma nova tentativa, nao mais
    assert r.erro
    assert r.conteudo["transferir"] == "consulta_falhou"
    assert r.conteudo["mensagem_ao_cliente"] == FRASE_VENDEDOR
    assert "já te confirmo" not in str(r.conteudo)
    assert r.estado == VAZIO


@pytest.mark.parametrize("nome", [COM_EFEITO, "registrar_interesse", "falsa"])
async def test_ferramenta_com_efeito_nao_repete_e_transfere(nome: str) -> None:
    """Falha inesperada de ferramenta que pode ter efeito (foto, registro): 1 chamada so."""
    handler = _Falha(1, RuntimeError("bug"))
    r = await _rodar(handler, nome)
    assert handler.chamadas == 1
    assert r.erro
    assert r.conteudo["transferir"] == "consulta_falhou"
    assert r.conteudo["mensagem_ao_cliente"] == FRASE_VENDEDOR


async def test_falha_inesperada_final_grava_ferramenta_erro_com_traceback() -> None:
    r = await _rodar(_Falha(2, RuntimeError("bug esquisito")), CONSULTA)
    erros = [e for e in r.eventos if e["tipo"] == "ferramenta_erro"]
    assert len(erros) == 1
    assert erros[0]["nome"] == CONSULTA
    assert erros[0]["entrada"] == {}
    assert "bug esquisito" in erros[0]["traceback"]
    assert "RuntimeError" in erros[0]["traceback"]
    assert len(erros[0]["traceback"]) <= 1500
    assert [e["tipo"] for e in r.eventos][-1] == "ferramenta"


async def test_estoque_fora_nao_grava_ferramenta_erro() -> None:
    r = await _rodar(_Falha(2, EstoqueIndisponivel("fora")), CONSULTA)
    assert [e["tipo"] for e in r.eventos] == ["ferramenta"]


async def test_estoque_fora_de_verdade_transfere_na_ferramenta_real() -> None:
    from tests.unit.application.agente.apoio_ferramentas import EstoqueFora

    amb = await criar_ambiente(estoque=EstoqueFora())
    r = await amb.rodar(
        "consultar_estoque", {"modelo": "iPhone 16", "capacidade": None, "cor": None}, VAZIO
    )
    assert r.erro
    assert r.conteudo["status"] == "estoque_indisponivel"
    assert r.conteudo["transferir"] == "consulta_falhou"


async def test_erro_de_regra_nao_repete_nem_transfere() -> None:
    handler = _Falha(5, ErroFerramenta("Falta o modelo."))
    r = await _rodar(handler)
    assert handler.chamadas == 1
    assert r.erro and "transferir" not in r.conteudo


def test_a_frase_do_vendedor_e_a_do_sistema() -> None:
    assert MSG_CLIENTE_ESTOQUE == FRASE_VENDEDOR


# --- varredura: nenhuma frase do sistema promete retorno (spec 029) ---------------------------


def _literais_do_app() -> list[tuple[str, str]]:
    raiz = Path(__file__).resolve().parents[3] / "app"
    achados: list[tuple[str, str]] = []
    for arquivo in raiz.rglob("*.py"):
        for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
            if isinstance(no, ast.Constant) and isinstance(no.value, str):
                achados.append((str(arquivo.relative_to(raiz)), no.value))
    return achados


def test_nenhuma_constante_do_codigo_promete_retorno() -> None:
    com_promessa = [(a, s) for a, s in _literais_do_app() if tem_promessa(s)]
    assert com_promessa == []


def test_nenhuma_constante_tem_ja_te_confirmo() -> None:
    ruins = [a for a, s in _literais_do_app() if "já te confirmo" in s.lower()]
    assert ruins == []
    assert "já te confirmo" not in FRASE_FALHA.lower()
    assert "já te confirmo" not in MSG_CLIENTE_GENERICA.lower()
