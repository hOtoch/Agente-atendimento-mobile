"""Campos novos do M13 no EstadoAtendimento: padrao, ida e volta e estado antigo."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, date, datetime

from app.application.agente.estado import EstadoAtendimento

CAMPOS_PADRAO: dict[str, object] = {
    "registro_cliente": None,
    "perfil_cliente": None,
    "nome_cliente": None,
    "tratamento": None,
    "pedidos_de_preco": 0,
    "perguntas_abertas": (),
    "upgrade_oferecido": False,
    "retirada": None,
    "fotos_enviadas": (),
    "data_retorno": None,
    "motivo_retorno": None,
    "decisor": None,
    "indicacoes": (),
    "ultima_mensagem_ia_em": None,
    "aviso_vendedor_em": None,
}


def _ida_e_volta(estado: EstadoAtendimento) -> EstadoAtendimento:
    return EstadoAtendimento.de_dict(json.loads(json.dumps(estado.para_dict())))


def test_padroes_dos_campos_novos() -> None:
    estado = EstadoAtendimento()
    for nome, padrao in CAMPOS_PADRAO.items():
        assert getattr(estado, nome) == padrao, nome


def test_estado_salvo_antes_do_m13_le_com_os_padroes() -> None:
    antigo = {
        "ficha": {},
        "desconto_liberado": "0.00",
        "estoque_consultado": True,
        "proposta_apresentada": False,
        "handoff_solicitado": False,
        "motivo_handoff": None,
        "ultima_proposta": None,
        "acordo": None,
        "troca_perguntada": True,
        "confirmacao": None,
        "pedido_confirmado": False,
        "desconto_pedido_antes": False,
        "negociacao": None,
    }
    estado = EstadoAtendimento.de_dict(antigo)
    for nome, padrao in CAMPOS_PADRAO.items():
        assert getattr(estado, nome) == padrao, nome
    assert estado == replace(EstadoAtendimento(), estoque_consultado=True, troca_perguntada=True)


def test_ida_e_volta_com_todos_os_campos_novos_preenchidos() -> None:
    estado = EstadoAtendimento(
        registro_cliente="novo",
        perfil_cliente="indeciso",
        nome_cliente="Maria da Silva",
        tratamento="Dona Maria",
        pedidos_de_preco=3,
        perguntas_abertas=({"pergunta": "aceita Pix?", "desde": "2026-11-30"},),
        upgrade_oferecido=True,
        retirada={"data": "2026-12-01", "hora": "10:00"},
        fotos_enviadas=("SKU-1", "SKU-2"),
        data_retorno=date(2026, 12, 15),
        motivo_retorno="espera o 13o salario",
        decisor="esposa",
        indicacoes=({"nome": "João", "telefone": "11999990000"},),
        ultima_mensagem_ia_em=datetime(2026, 11, 30, 12, 0, tzinfo=UTC),
        aviso_vendedor_em=datetime(2026, 11, 30, 12, 5, tzinfo=UTC),
    )
    volta = _ida_e_volta(estado)
    assert volta == estado
    assert isinstance(volta.perguntas_abertas, tuple)
    assert isinstance(volta.fotos_enviadas, tuple)
    assert isinstance(volta.indicacoes, tuple)
    assert volta.data_retorno == date(2026, 12, 15)
    assert volta.ultima_mensagem_ia_em == datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


def test_ida_e_volta_do_estado_vazio_continua_igual() -> None:
    assert _ida_e_volta(EstadoAtendimento()) == EstadoAtendimento()
