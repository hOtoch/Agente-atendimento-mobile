"""Contrato da `RepositorioCadastroErp` na memoria e a serializacao jsonb do SQL (EQ-301)."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest

from app.adapters.outbound.db import cadastro_erp as sql
from app.application.cadastro_erp_memoria import RepositorioCadastroErpMemoria
from app.application.cadastro_erp_portas import RepositorioCadastroErp
from app.domain.cadastro_erp import CorrecaoItem, RegrasCadastroErp
from tests.contract.contrato_repositorio_cadastro_erp import (
    ContratoRepositorioCadastroErp,
    item,
    pendente,
    regras_ricas,
    sugestao,
    vistos,
)


class TestRepositorioCadastroErpMemoria(ContratoRepositorioCadastroErp):
    @pytest.fixture
    def repo(self) -> RepositorioCadastroErp:
        return RepositorioCadastroErpMemoria()


# --- serializacao jsonb (funcoes puras do SQL): ida e volta sem perda --------------------------


def _ida_e_volta(
    para_json: Callable[[Any], Any], de_json: Callable[[Any], Any], valor: object
) -> object:
    bruto = para_json(valor)
    return de_json(json.loads(json.dumps(bruto)))  # o que o jsonb faz: so tipos JSON


def test_regras_ida_e_volta() -> None:
    for regras in (regras_ricas(), RegrasCadastroErp.padrao()):
        assert _ida_e_volta(sql.regras_para_json, sql.regras_de_json, regras) == regras


def test_regras_de_json_devolve_colecoes_imutaveis() -> None:
    lidas = sql.regras_de_json(json.loads(json.dumps(sql.regras_para_json(regras_ricas()))))
    with pytest.raises(TypeError):
        lidas.estados[1] = None  # type: ignore[index]
    assert isinstance(lidas.tipos_celular, frozenset)


def test_item_ida_e_volta_sem_perder_o_centavo() -> None:
    for i in (
        item(1),
        item(2, preco=None, tipo=None, disponibilidade=None, estado_id=None, capacidade_id=None),
    ):
        assert _ida_e_volta(sql.item_para_json, sql.item_de_json, i) == i
    assert str(sql.item_de_json(sql.item_para_json(item(1))).preco.valor) == "1999.90"  # type: ignore[union-attr]


def test_parcial_e_sugestao_ida_e_volta() -> None:
    parcial = pendente(1).parcial
    for p in (parcial, CorrecaoItem()):
        assert _ida_e_volta(sql.correcao_para_json, sql.correcao_de_json, p) == p
    s = sugestao()
    assert _ida_e_volta(sql.sugestao_para_json, sql.sugestao_de_json, s) == s


def test_vistos_ida_e_volta() -> None:
    assert _ida_e_volta(sql.vistos_para_json, sql.vistos_de_json, vistos()) == vistos()
