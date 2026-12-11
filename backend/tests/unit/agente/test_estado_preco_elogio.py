"""Spec 026: `preco_pendente` e `elogiado` no estado (padrao, ida e volta, estado antigo)."""

from __future__ import annotations

import json
from dataclasses import replace

from app.application.agente.estado import (
    EstadoAtendimento,
    chave_aparelho,
    elogio_ja_feito,
)
from app.domain.valores import Capacidade, ModeloAparelho


def _ida_e_volta(estado: EstadoAtendimento) -> EstadoAtendimento:
    return EstadoAtendimento.de_dict(json.loads(json.dumps(estado.para_dict())))


def _confirmado(modelo: str, capacidade: int, *, elogiado: str | None = None) -> EstadoAtendimento:
    ficha = EstadoAtendimento().ficha.com_interesse(
        modelo=ModeloAparelho.de(modelo),
        capacidade=Capacidade(capacidade),
        sku_estoque_confirmado="SKU",
    )
    return replace(EstadoAtendimento(), ficha=ficha, elogiado=elogiado)


def test_padroes() -> None:
    estado = EstadoAtendimento()
    assert estado.preco_pendente is False
    assert estado.elogiado is None


def test_ida_e_volta_com_os_campos_novos() -> None:
    estado = replace(EstadoAtendimento(), preco_pendente=True, elogiado="iPhone 15|256GB")
    assert _ida_e_volta(estado) == estado
    assert estado.para_dict()["preco_pendente"] is True
    assert estado.para_dict()["elogiado"] == "iPhone 15|256GB"


def test_estado_antigo_le_com_os_padroes() -> None:
    antigo = EstadoAtendimento().para_dict()
    del antigo["preco_pendente"]
    del antigo["elogiado"]
    lido = EstadoAtendimento.de_dict(antigo)
    assert lido.preco_pendente is False and lido.elogiado is None


def test_chave_do_aparelho_e_modelo_e_capacidade() -> None:
    assert chave_aparelho(_confirmado("iPhone 15", 256)) == "iPhone 15|256GB"
    assert chave_aparelho(EstadoAtendimento()) is None


def test_elogio_ja_feito_so_para_o_mesmo_aparelho_confirmado() -> None:
    chave = chave_aparelho(_confirmado("iPhone 15", 256))
    assert elogio_ja_feito(_confirmado("iPhone 15", 256, elogiado=chave)) is True
    # outro aparelho confirmado depois: o elogio vale de novo
    assert elogio_ja_feito(_confirmado("iPhone 16", 128, elogiado=chave)) is False
    assert elogio_ja_feito(_confirmado("iPhone 15", 256)) is False
    assert elogio_ja_feito(EstadoAtendimento(elogiado=chave)) is False
