"""`consultar_estoque` na ordem capacidade -> condicao -> cor, com a bateria so depois da escolha
do seminovo e sem "ultimas unidades" (spec 037, EQ-248).

Caso de 2026-12-14: a lista do iPhone 15 256GB (rosa, novo e seminovo) falou de "ultimas unidades"
e do aviso de bateria do seminovo antes de o cliente escolher a condicao.
"""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from app.domain.estoque import Condicao
from app.domain.preferencia import CampoPreferencia
from app.domain.valores import ModeloAparelho

from .apoio_ferramentas import Ambiente, criar_ambiente, item

VAZIO = EstadoAtendimento()
SEMI = Condicao.SEMINOVO

# iPhone 15 256GB rosa ("Pink" no cadastro): um novo e um seminovo (a ultima unidade de cada).
ITENS_ROSA = [
    item("N15-256-PINK", "iPhone 15", 256, "Pink", 5200, qtd=1),
    item("S15-256-PINK", "iPhone 15", 256, "Pink", 4300, qtd=1, condicao=SEMI, bateria=91),
]
# iPhone 15 128GB: o novo em preto e rosa; o seminovo em preto
ITENS_CORES = [
    item("N15-128-BLACK", "iPhone 15", 128, "Black", 4199, qtd=3),
    item("N15-128-PINK", "iPhone 15", 128, "Pink", 4199, qtd=2),
    item("S15-128-BLACK", "iPhone 15", 128, "Black", 3500, qtd=2, condicao=SEMI, bateria=88),
]


async def _consultar(
    amb: Ambiente, estado: EstadoAtendimento = VAZIO, **entrada: Any
) -> ResultadoFerramenta:
    base = {"modelo": "iPhone 15", "capacidade": None, "cor": None}
    r = await amb.rodar("consultar_estoque", {**base, **entrada}, estado)
    assert not r.erro, r.conteudo
    return r


def _tudo(r: ResultadoFerramenta) -> str:
    return json.dumps(r.conteudo, ensure_ascii=False).lower()


# --- etapa das condicoes ------------------------------------------------------------------------


async def test_etapa_condicoes_com_cor_unica_em_portugues_caso_2026_12_14() -> None:
    amb = await criar_ambiente(ITENS_ROSA)
    r = await _consultar(amb, capacidade="256GB")
    c = r.conteudo
    assert c["etapa"] == "condicoes"
    assert c["condicoes"] == [
        {"condicao": "novo", "unidades": 1},
        {"condicao": "seminovo", "unidades": 1},
    ]
    assert c["texto_pronto"] == (
        "Tenho o iPhone 15 256GB rosa nas condições novo e seminovo. Prefere o novo ou o seminovo?"
    )
    assert "pink" not in _tudo(r)
    assert "ultimas_unidades" not in _tudo(r)
    assert "bateria" not in _tudo(r)
    assert "91" not in _tudo(r)
    assert r.estado.ficha.interesse.sku_estoque_confirmado is None
    assert r.estado.ficha.interesse.capacidade is not None


async def test_condicoes_sem_cor_unica_nao_cita_cor() -> None:
    amb = await criar_ambiente(ITENS_CORES)
    r = await _consultar(amb, capacidade="128GB")
    c = r.conteudo
    assert c["etapa"] == "condicoes"
    assert c["texto_pronto"].startswith("Tenho o iPhone 15 128GB nas condições novo e seminovo.")
    assert "rosa" not in c["texto_pronto"] and "preto" not in c["texto_pronto"]
    assert c["condicoes"] == [
        {"condicao": "novo", "unidades": 5},
        {"condicao": "seminovo", "unidades": 2},
    ]


async def test_capacidade_unica_vai_direto_para_as_condicoes() -> None:
    amb = await criar_ambiente(ITENS_ROSA)
    r = await _consultar(amb)  # sem capacidade, mas o modelo so tem 256GB
    assert r.conteudo["etapa"] == "condicoes"
    assert r.estado.ficha.interesse.capacidade is not None


async def test_condicao_dita_pula_a_etapa() -> None:
    amb = await criar_ambiente(ITENS_CORES)
    r = await _consultar(amb, capacidade="128GB", condicao="novo")
    assert r.conteudo["etapa"] == "cores"
    assert {x["cor"] for x in r.conteudo["cores"]} == {"preto", "rosa"}


async def test_condicao_da_ficha_pula_a_etapa() -> None:
    amb = await criar_ambiente(ITENS_CORES)
    r1 = await _consultar(amb, capacidade="128GB", condicao="novo")
    r2 = await _consultar(amb, r1.estado, capacidade="128GB")
    assert r2.conteudo["etapa"] == "cores"


async def test_condicoes_antes_das_cores_e_cores_depois_da_escolha() -> None:
    amb = await criar_ambiente(ITENS_CORES)
    r1 = await _consultar(amb, capacidade="128GB")
    assert r1.conteudo["etapa"] == "condicoes"
    r2 = await _consultar(amb, r1.estado, capacidade="128GB", condicao="novo")
    assert r2.conteudo["etapa"] == "cores"


async def test_cor_unica_sem_pergunta() -> None:
    """Condicao novo e uma cor so: a ferramenta diz a cor, sem perguntar, e confirma o item."""
    amb = await criar_ambiente(ITENS_ROSA)
    r = await _consultar(amb, capacidade="256GB", condicao="novo")
    c = r.conteudo
    assert c["sku_confirmado"] == "N15-256-PINK"
    assert c["cor_unica"] == "rosa"
    assert "pergunte" not in c["mensagem"].lower() or "sem perguntar" in c["mensagem"].lower()
    assert "etapa" not in c


async def test_uma_condicao_so_segue_para_as_cores_e_diz_qual_e() -> None:
    itens = [
        item("A", "iPhone 15", 128, "Black", 4199),
        item("B", "iPhone 15", 128, "Pink", 4199),
    ]
    amb = await criar_ambiente(itens)
    r = await _consultar(amb, capacidade="128GB")
    c = r.conteudo
    assert c["etapa"] == "cores"
    assert c["condicao_unica"] == "novo"  # so novo e o esperado: o texto nao precisa dizer
    assert "Qual cor você prefere?" in c["texto_pronto"]


async def test_so_seminovo_o_texto_diz_antes_da_lista() -> None:
    itens = [
        item("A", "iPhone 15", 128, "Black", 3500, condicao=SEMI, bateria=90),
        item("B", "iPhone 15", 128, "Pink", 3500, condicao=SEMI, bateria=92),
    ]
    amb = await criar_ambiente(itens)
    r = await _consultar(amb, capacidade="128GB")
    c = r.conteudo
    assert c["etapa"] == "cores"
    assert c["condicao_unica"] == "seminovo"
    assert c["texto_pronto"].splitlines()[0] == "Dessa capacidade tenho só o seminovo."
    assert "90" not in json.dumps(c)  # a lista de cores nao leva a bateria


async def test_nao_ha_etapa_de_condicoes_com_so_seminovos_ou_so_novos() -> None:
    amb = await criar_ambiente([i for i in ITENS_CORES if i.condicao is SEMI])
    r = await _consultar(amb, capacidade="128GB")
    assert r.conteudo["sku_confirmado"] == "S15-128-BLACK"


# --- "tanto faz" / pergunta ignorada: a mais cara -----------------------------------------------


def _sem_pref(campo: CampoPreferencia) -> EstadoAtendimento:
    ficha = VAZIO.ficha.com_interesse(
        modelo=ModeloAparelho.de("iPhone 15"), sem_preferencia=frozenset({campo})
    )
    return replace(VAZIO, ficha=ficha)


async def test_condicao_sem_preferencia_assume_a_mais_cara_e_diz() -> None:
    amb = await criar_ambiente(ITENS_ROSA)
    r = await _consultar(amb, _sem_pref(CampoPreferencia.CONDICAO), capacidade="256GB")
    c = r.conteudo
    assert c["sku_confirmado"] == "N15-256-PINK"  # o novo custa mais
    assert c["assumida"] == "te passo o valor do novo; se preferir o seminovo, me avisa"
    assert c.get("etapa") != "condicoes"


async def test_condicao_assumida_seminovo_mostra_a_bateria() -> None:
    itens = [
        item("N", "iPhone 15", 256, "Pink", 3000, qtd=3),
        item("S", "iPhone 15", 256, "Pink", 4300, qtd=3, condicao=SEMI, bateria=90),
    ]
    amb = await criar_ambiente(itens)
    r = await _consultar(amb, _sem_pref(CampoPreferencia.CONDICAO), capacidade="256GB")
    assert r.conteudo["sku_confirmado"] == "S"
    assert "seminovo" in r.conteudo["assumida"]
    assert r.conteudo["opcao"]["bateria_pct"] == 90


async def test_capacidade_sem_preferencia_assume_a_mais_cara() -> None:
    itens = [
        item("A", "iPhone 15", 128, "Pink", 4199, qtd=3),
        item("B", "iPhone 15", 256, "Pink", 5200, qtd=3),
    ]
    amb = await criar_ambiente(itens)
    r = await _consultar(amb, _sem_pref(CampoPreferencia.CAPACIDADE))
    assert r.conteudo["sku_confirmado"] == "B"
    assert r.conteudo["assumida"] == (
        "te passo o valor do de 256GB; se preferir outra capacidade, me avisa"
    )
    assert r.estado.ficha.interesse.capacidade is not None


async def test_cor_sem_preferencia_assume_a_mais_cara_em_portugues() -> None:
    itens = [
        item("A", "iPhone 15", 128, "Black", 4199, qtd=3),
        item("B", "iPhone 15", 128, "Pink", 4399, qtd=1),
    ]
    amb = await criar_ambiente(itens)
    r = await _consultar(amb, _sem_pref(CampoPreferencia.COR), capacidade="128GB")
    assert r.conteudo["sku_confirmado"] == "B"
    assert r.conteudo["assumida"] == "te passo o valor na cor rosa; se preferir outra, me avisa"


async def test_sem_assumida_quando_ninguem_ficou_em_aberto() -> None:
    amb = await criar_ambiente(ITENS_CORES)
    r = await _consultar(amb, capacidade="128GB")
    assert "assumida" not in r.conteudo


# --- nunca "ultimas unidades" -------------------------------------------------------------------


async def test_sem_ultimas_unidades_em_nenhuma_etapa() -> None:
    itens = [
        item("A", "iPhone 15", 128, "Black", 4199, qtd=1),
        item("B", "iPhone 15", 128, "Pink", 4199, qtd=2),
        item("C", "iPhone 15", 128, "Black", 3500, qtd=1, condicao=SEMI, bateria=88),
        item("D", "iPhone 15", 256, "Black", 5200, qtd=1),
    ]
    amb = await criar_ambiente(itens)
    consultas = [
        {},
        {"capacidade": "128GB"},
        {"capacidade": "128GB", "condicao": "novo"},
        {"capacidade": "128GB", "condicao": "novo", "cor": "Black"},
        {"capacidade": "128GB", "condicao": "seminovo"},
    ]
    for entrada in consultas:
        r = await _consultar(amb, **entrada)
        assert "ultimas" not in _tudo(r), entrada
        assert "últimas" not in _tudo(r), entrada
    r = await amb.rodar("confirmar_item", {"sku": "A"}, VAZIO)
    assert "ultimas" not in json.dumps(r.conteudo).lower()
