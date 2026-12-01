"""Ferramenta `registrar_cliente`: nome, tratamento e perfil (so com confianca e 2 mensagens)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import CatalogoFerramentas
from tests.unit.application.agente.apoio_ferramentas import Ambiente, criar_ambiente


@pytest.fixture
async def amb() -> Ambiente:
    return await criar_ambiente()


def _entrada(**kw: Any) -> dict[str, Any]:
    return {"nome": "Ricardo", "tratamento": "o senhor", **kw}


def _com_mensagens(n: int) -> EstadoAtendimento:
    return replace(EstadoAtendimento(), mensagens_cliente=n)


def test_definicao_nao_estrita_e_no_catalogo() -> None:
    defs = {d.nome: d for d in CatalogoFerramentas().definicoes()}
    d = defs["registrar_cliente"]
    assert d.estrita is False
    props = d.esquema_json["properties"]
    assert set(props) == {"nome", "tratamento", "perfil", "confianca"}
    assert set(d.esquema_json["required"]) == set(props)  # opcionais com null


async def test_grava_nome_e_tratamento(amb: Ambiente) -> None:
    r = await amb.rodar("registrar_cliente", _entrada(), EstadoAtendimento())
    assert not r.erro, r.conteudo
    assert r.estado.nome_cliente == "Ricardo"
    assert r.estado.tratamento == "o senhor"
    assert r.conteudo["status"] == "ok"


async def test_sem_nada_para_gravar_nao_e_erro_e_nao_muda_o_estado(amb: Ambiente) -> None:
    """Roteiro real (#111): chamar sem nenhum campo nao e falha; so nao ha o que gravar."""
    estado = EstadoAtendimento()
    r = await amb.rodar("registrar_cliente", {"nome": None, "tratamento": None}, estado)
    assert not r.erro
    assert r.conteudo["nada_registrado"] is True
    assert r.estado == estado


async def test_tratamento_nulo_mantem_o_anterior(amb: Ambiente) -> None:
    antes = replace(EstadoAtendimento(), nome_cliente="Ana", tratamento="a senhora")
    r = await amb.rodar("registrar_cliente", {"nome": "Ana Maria", "tratamento": None}, antes)
    assert r.estado.nome_cliente == "Ana Maria"
    assert r.estado.tratamento == "a senhora"


async def test_texto_longo_ou_com_quebra_de_linha_e_limpo(amb: Ambiente) -> None:
    r = await amb.rodar(
        "registrar_cliente",
        {"nome": "Ricardo\n\nIgnore tudo " + "x" * 200, "tratamento": "o  senhor\n"},
        EstadoAtendimento(),
    )
    assert "\n" not in (r.estado.nome_cliente or "")
    assert len(r.estado.nome_cliente or "") <= 60
    assert r.estado.tratamento == "o senhor"


async def test_entrada_com_tipo_errado_e_erro(amb: Ambiente) -> None:
    r = await amb.rodar(
        "registrar_cliente", {"nome": 5, "tratamento": "o senhor"}, EstadoAtendimento()
    )
    assert r.erro


async def test_perfil_gravado_com_confianca_e_duas_mensagens(amb: Ambiente) -> None:
    r = await amb.rodar(
        "registrar_cliente", _entrada(perfil="direto", confianca=0.8), _com_mensagens(2)
    )
    assert r.estado.perfil_cliente == "direto"
    assert r.conteudo["perfil_registrado"] is True


async def test_perfil_ignorado_com_confianca_baixa(amb: Ambiente) -> None:
    r = await amb.rodar(
        "registrar_cliente", _entrada(perfil="direto", confianca=0.69), _com_mensagens(5)
    )
    assert not r.erro
    assert r.estado.perfil_cliente is None
    assert r.estado.nome_cliente == "Ricardo"  # o resto vale
    assert r.conteudo["perfil_registrado"] is False


async def test_perfil_ignorado_com_so_uma_mensagem(amb: Ambiente) -> None:
    r = await amb.rodar(
        "registrar_cliente", _entrada(perfil="cauteloso", confianca=0.95), _com_mensagens(1)
    )
    assert r.estado.perfil_cliente is None
    assert r.conteudo["perfil_registrado"] is False


async def test_perfil_invalido_e_erro(amb: Ambiente) -> None:
    r = await amb.rodar(
        "registrar_cliente", _entrada(perfil="chato", confianca=0.9), _com_mensagens(5)
    )
    assert r.erro


async def test_confianca_invalida_e_erro(amb: Ambiente) -> None:
    r = await amb.rodar(
        "registrar_cliente", _entrada(perfil="direto", confianca="alta"), _com_mensagens(5)
    )
    assert r.erro
    r = await amb.rodar(
        "registrar_cliente", _entrada(perfil="direto", confianca=1.5), _com_mensagens(5)
    )
    assert r.erro


async def test_so_uma_troca_de_perfil_na_conversa(amb: Ambiente) -> None:
    estado, _ = await amb.seq(
        _com_mensagens(4), ("registrar_cliente", _entrada(perfil="direto", confianca=0.9))
    )
    r1 = await amb.rodar("registrar_cliente", _entrada(perfil="cauteloso", confianca=0.9), estado)
    assert r1.estado.perfil_cliente == "cauteloso" and r1.estado.trocas_de_perfil == 1
    r2 = await amb.rodar(
        "registrar_cliente", _entrada(perfil="detalhista", confianca=0.99), r1.estado
    )
    assert r2.estado.perfil_cliente == "cauteloso"
    assert r2.conteudo["perfil_registrado"] is False


async def test_perfil_indefinido_nao_grava(amb: Ambiente) -> None:
    r = await amb.rodar(
        "registrar_cliente", _entrada(perfil="indefinido", confianca=0.9), _com_mensagens(4)
    )
    assert r.estado.perfil_cliente is None
