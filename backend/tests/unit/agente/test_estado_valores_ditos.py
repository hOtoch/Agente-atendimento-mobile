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
