"""Spec 056 (EQ-432): `valores_ditos` no estado (padrao, ida e volta, estado antigo)."""

from __future__ import annotations

import json
from dataclasses import replace

from app.application.agente.estado import EstadoAtendimento


def test_padrao_vazio() -> None:
    assert EstadoAtendimento().valores_ditos == ()


def test_ida_e_volta() -> None:
    estado = replace(EstadoAtendimento(), valores_ditos=("5984.05", "593.10"))
    dados = json.loads(json.dumps(estado.para_dict()))
    assert dados["valores_ditos"] == ["5984.05", "593.10"]
    assert EstadoAtendimento.de_dict(dados) == estado


def test_estado_antigo_sem_a_chave_le_vazio() -> None:
    dados = EstadoAtendimento().para_dict()
    del dados["valores_ditos"]
    assert EstadoAtendimento.de_dict(dados).valores_ditos == ()


# --- pedido_antes_do_nome (EQ-435) ---------------------------------------------------------


def test_pedido_antes_do_nome_padrao_e_ida_e_volta() -> None:
    assert EstadoAtendimento().pedido_antes_do_nome is None
    estado = replace(EstadoAtendimento(), pedido_antes_do_nome="quanto ta o iphone 17?")
    dados = json.loads(json.dumps(estado.para_dict()))
    assert dados["pedido_antes_do_nome"] == "quanto ta o iphone 17?"
    assert EstadoAtendimento.de_dict(dados) == estado


def test_estado_antigo_sem_pedido_antes_do_nome_le_none() -> None:
    dados = EstadoAtendimento().para_dict()
    del dados["pedido_antes_do_nome"]
    assert EstadoAtendimento.de_dict(dados).pedido_antes_do_nome is None


# --- marca_pedida (spec 060, EQ-464) -------------------------------------------------------


def test_marca_pedida_padrao_e_ida_e_volta() -> None:
    assert EstadoAtendimento().marca_pedida is None
    estado = replace(EstadoAtendimento(), marca_pedida="Apple")
    dados = json.loads(json.dumps(estado.para_dict()))
    assert dados["marca_pedida"] == "Apple"
    assert EstadoAtendimento.de_dict(dados) == estado


def test_estado_antigo_sem_marca_pedida_le_none() -> None:
    dados = EstadoAtendimento().para_dict()
    del dados["marca_pedida"]
    assert EstadoAtendimento.de_dict(dados).marca_pedida is None
