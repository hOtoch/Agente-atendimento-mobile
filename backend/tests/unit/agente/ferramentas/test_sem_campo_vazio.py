"""Varredura: nenhuma ferramenta devolve ao modelo texto de campo vazio ("sem X cadastrado").

So teste: o que a varredura achar e relatado, a correcao e do modulo da ferramenta. Os casos que
hoje devolvem o texto estao marcados `xfail(strict=True)`: ao corrigir a ferramenta o teste passa
a falhar ("XPASS") e o marcador sai.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.texto_resposta import tem_campo_vazio_no_texto
from app.application.config.entradas import EntradaPagamento
from app.domain.estoque import Condicao
from tests.unit.application.agente.apoio_ferramentas import (
    COMPRA_HOJE_12X,
    INTERESSE_16,
    USADO_EXEMPLO,
    Ambiente,
    confirmar,
    criar_ambiente,
    item,
)


def _textos(valor: Any) -> Iterator[str]:
    if isinstance(valor, str):
        yield valor
    elif isinstance(valor, dict):
        for v in valor.values():
            yield from _textos(v)
    elif isinstance(valor, (list, tuple)):
        for v in valor:
            yield from _textos(v)


def _frases_com_campo_vazio(conteudo: Any) -> list[str]:
    return [t for t in _textos(conteudo) if tem_campo_vazio_no_texto(t)]


async def _loja_sem_config(amb: Ambiente) -> None:
    """Sem chave Pix e sem endereco/horarios: o que a loja nova ainda nao preencheu."""
    atual = await amb.casos.obter_pagamento(amb.loja_id)
    await amb.casos.atualizar_pagamento(
        amb.loja_id,
        EntradaPagamento(
            aceita_pix=atual.formas.pix,
            aceita_debito=atual.formas.debito,
            aceita_credito=atual.formas.credito,
            chave_pix_tipo=None,
            chave_pix=None,
            chave_pix_favorecido=None,
        ),
    )
    perfil = await amb.casos.obter_perfil(amb.loja_id)
    assert perfil is not None
    await amb.casos.atualizar_perfil(amb.loja_id, replace(perfil, endereco="", horarios={}))


async def test_texto_do_detector_pega_o_que_interessa() -> None:
    assert _frases_com_campo_vazio({"a": ["ok", {"b": "sem percentual cadastrado"}]}) == [
        "sem percentual cadastrado"
    ]


async def test_estoque_com_todos_os_dados_nao_devolve_campo_vazio() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar("consultar_estoque", INTERESSE_16, EstadoAtendimento())
    assert _frases_com_campo_vazio(r.conteudo) == []


@pytest.mark.xfail(
    strict=True,
    reason="consultar_estoque: _INSTRUCAO_SEM_BATERIA diz 'A bateria deste seminovo não está "
    "cadastrada' (ferramentas/estoque.py); relatado ao orquestrador",
)
async def test_seminovo_sem_bateria_nao_devolve_texto_de_campo_vazio() -> None:
    amb = await criar_ambiente(
        [item("IP12-128-PRETO", "iPhone 12", 128, "Preto", 1999, condicao=Condicao.SEMINOVO)]
    )
    r = await amb.rodar(
        "consultar_estoque", {"modelo": "iPhone 12", "capacidade": "128GB"}, EstadoAtendimento()
    )
    assert _frases_com_campo_vazio(r.conteudo) == []


@pytest.mark.xfail(
    strict=True,
    reason="consultar_estoque: aviso 'seminovo sem bateria cadastrada' com bateria_minima "
    "(ferramentas/estoque.py); relatado ao orquestrador",
)
async def test_bateria_minima_com_seminovo_sem_dado_nao_devolve_campo_vazio() -> None:
    amb = await criar_ambiente(
        [
            item("A", "iPhone 12", 128, "Preto", 1999, condicao=Condicao.SEMINOVO),
            item("B", "iPhone 12", 128, "Azul", 1999, condicao=Condicao.SEMINOVO, bateria=90),
        ]
    )
    r = await amb.rodar(
        "consultar_estoque",
        {"modelo": "iPhone 12", "capacidade": "128GB", "bateria_minima": 85},
        EstadoAtendimento(),
    )
    assert _frases_com_campo_vazio(r.conteudo) == []


@pytest.mark.xfail(
    strict=True,
    reason="fechar_acordo: _PIX_NA_LOJA diz 'A loja não cadastrou chave Pix' (agente/acordo.py); "
    "relatado ao orquestrador",
)
async def test_fechar_acordo_sem_chave_pix_nao_devolve_campo_vazio() -> None:
    amb = await criar_ambiente()
    await _loja_sem_config(amb)
    pix = {**COMPRA_HOJE_12X, "tipo_pagamento": "pix", "parcelas": None, "bandeira": None}
    estado, _ = await amb.seq(
        EstadoAtendimento(),
        ("registrar_interesse", INTERESSE_16),
        ("consultar_estoque", INTERESSE_16),
        ("registrar_usado", USADO_EXEMPLO),
        ("registrar_compra", pix),
        ("calcular_proposta", {}),
    )
    estado = await confirmar(amb, estado)
    r = await amb.rodar("fechar_acordo", {}, estado)
    assert not r.erro, r.conteudo
    assert _frases_com_campo_vazio(r.conteudo) == []


async def test_mensagem_ao_cliente_do_fechamento_sem_config_e_limpa() -> None:
    """O texto que vai ao cliente (diferente do que vai ao modelo) nunca expoe campo vazio."""
    amb = await criar_ambiente()
    await _loja_sem_config(amb)
    pix = {**COMPRA_HOJE_12X, "tipo_pagamento": "pix", "parcelas": None, "bandeira": None}
    estado, _ = await amb.seq(
        EstadoAtendimento(),
        ("registrar_interesse", INTERESSE_16),
        ("consultar_estoque", INTERESSE_16),
        ("registrar_usado", USADO_EXEMPLO),
        ("registrar_compra", pix),
        ("calcular_proposta", {}),
    )
    estado = await confirmar(amb, estado)
    r = await amb.rodar("fechar_acordo", {}, estado)
    assert _frases_com_campo_vazio(r.conteudo["mensagem_ao_cliente"]) == []


async def test_proposta_e_ficha_sem_config_nao_devolvem_campo_vazio() -> None:
    amb = await criar_ambiente()
    await _loja_sem_config(amb)
    estado = EstadoAtendimento()
    for nome, entrada in [
        ("registrar_interesse", INTERESSE_16),
        ("consultar_estoque", INTERESSE_16),
        ("registrar_usado", USADO_EXEMPLO),
        ("registrar_compra", COMPRA_HOJE_12X),
        ("calcular_proposta", {}),
    ]:
        r = await amb.rodar(nome, entrada, estado)
        estado = r.estado
        assert _frases_com_campo_vazio(r.conteudo) == [], nome
    assert replace(estado) == estado
