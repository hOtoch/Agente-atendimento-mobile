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
from app.domain.perfil_atendimento import Ritmo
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


async def test_cor_unica_pergunta_se_pode_prosseguir() -> None:
    """Condicao novo e uma cor so, que o cliente nao disse: foi a busca que completou a escolha
    (spec 048), entao a ferramenta mostra a opcao e pergunta; nada fica confirmado."""
    amb = await criar_ambiente(ITENS_ROSA)
    r = await _consultar(amb, capacidade="256GB", condicao="novo")
    c = r.conteudo
    assert c["etapa"] == "opcao_unica"
    assert c["opcao"]["sku"] == "N15-256-PINK" and c["opcao"]["cor"] == "rosa"
    assert c["texto_pronto"].splitlines()[1] == "• iPhone 15 256GB Rosa (Novo)"
    assert "sku_confirmado" not in c
    assert r.estado.ficha.interesse.sku_estoque_confirmado is None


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
    assert r.conteudo["etapa"] == "opcao_unica"  # um aparelho so, e a cor a busca que achou
    assert r.conteudo["opcao"]["sku"] == "S15-128-BLACK"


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
    # o codigo separou o novo (o mais caro), mas o cliente nao escolheu: mostra e pergunta
    assert c["etapa"] == "opcao_unica"
    assert c["opcao"]["sku"] == "N15-256-PINK"
    assert "assumida" not in c  # o texto_pronto ja mostra o que foi separado


async def test_condicao_assumida_seminovo_mostra_a_bateria() -> None:
    itens = [
        item("N", "iPhone 15", 256, "Pink", 3000, qtd=3),
        item("S", "iPhone 15", 256, "Pink", 4300, qtd=3, condicao=SEMI, bateria=90),
    ]
    amb = await criar_ambiente(itens)
    r = await _consultar(amb, _sem_pref(CampoPreferencia.CONDICAO), capacidade="256GB")
    assert r.conteudo["etapa"] == "opcao_unica"
    assert r.conteudo["opcao"]["sku"] == "S"
    assert r.conteudo["opcao"]["bateria_pct"] == 90
    assert "Seminovo, bateria 90%" in r.conteudo["texto_pronto"]


async def test_capacidade_sem_preferencia_assume_a_mais_cara() -> None:
    itens = [
        item("A", "iPhone 15", 128, "Pink", 4199, qtd=3),
        item("B", "iPhone 15", 256, "Pink", 5200, qtd=3),
    ]
    amb = await criar_ambiente(itens)
    r = await _consultar(amb, _sem_pref(CampoPreferencia.CAPACIDADE))
    assert r.conteudo["etapa"] == "opcao_unica"
    assert r.conteudo["opcao"]["sku"] == "B"
    # o "tanto faz" escolheu entre duas capacidades: "apenas esta opção" seria falso (PR #486)
    assert r.conteudo["texto_pronto"].startswith("Separei o iPhone 15 256GB Rosa (Novo) para você.")
    assert r.estado.ficha.interesse.capacidade is not None
    assert r.estado.ficha.interesse.sku_estoque_confirmado is None


async def test_cor_sem_preferencia_assume_a_mais_cara_em_portugues() -> None:
    itens = [
        item("A", "iPhone 15", 128, "Black", 4199, qtd=3),
        item("B", "iPhone 15", 128, "Pink", 4399, qtd=1),
    ]
    amb = await criar_ambiente(itens)
    r = await _consultar(amb, _sem_pref(CampoPreferencia.COR), capacidade="128GB")
    assert r.conteudo["etapa"] == "opcao_unica"
    assert r.conteudo["opcao"]["sku"] == "B"
    assert r.conteudo["texto_pronto"].startswith("Separei o iPhone 15 128GB Rosa (Novo) para você.")
    assert "apenas esta opção" not in r.conteudo["texto_pronto"]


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


# --- spec 050 (EQ-357): perguntas no tom da loja e a pergunta do uso no consultivo --------------

LOJA_DESCONTRAIDA = {"fonte_estilo": "loja", "tom_resposta": "informal", "emoji_resposta": "livre"}
LOJA_FORMAL = {"fonte_estilo": "loja", "tom_resposta": "formal", "emoji_resposta": "nunca"}


async def _consultar_com(
    amb: Ambiente, estado: EstadoAtendimento, **entrada: Any
) -> ResultadoFerramenta:
    return await _consultar(amb, estado, **entrada)


async def test_etapa_uso_no_consultivo() -> None:
    """Ritmo consultivo e uso nao dito: a etapa do modelo sem capacidade e a pergunta do uso, uma
    vez; depois a das capacidades."""
    amb = await criar_ambiente(ITENS_CORES)
    amb = replace(amb, ctx=replace(amb.ctx, ritmo=Ritmo.CONSULTIVO))
    r = await _consultar(amb)
    c = r.conteudo
    assert c["etapa"] == "uso"
    assert c["texto_pronto"] == (
        "Para te indicar a melhor opção, como você vai usar o aparelho: fotos, jogos, trabalho?"
    )
    assert "capacidades" not in c
    assert r.estado.uso_perguntado is True
    r2 = await _consultar(amb, r.estado)
    assert r2.conteudo["etapa"] != "uso"


async def test_etapa_uso_no_tom_da_loja() -> None:
    amb = await criar_ambiente(ITENS_CORES)
    amb = replace(amb, ctx=replace(amb.ctx, ritmo=Ritmo.CONSULTIVO))
    r = await _consultar(amb, EstadoAtendimento(**LOJA_DESCONTRAIDA))
    assert r.conteudo["texto_pronto"] == (
        "Pra eu te indicar o ideal: vai usar mais pra quê, fotos, jogos, trabalho? 🤔"
    )


async def test_direto_ou_uso_dito_nao_tem_etapa_uso() -> None:
    amb = await criar_ambiente(ITENS_CORES)
    r = await _consultar(amb)
    assert r.conteudo["etapa"] != "uso"
    amb = replace(amb, ctx=replace(amb.ctx, ritmo=Ritmo.CONSULTIVO))
    estado = EstadoAtendimento()
    estado = replace(estado, ficha=estado.ficha.com(uso="fotos"))
    r = await _consultar(amb, estado)
    assert r.conteudo["etapa"] != "uso"
    # o uso na ficha continua valendo com a capacidade dita
    r = await _consultar(amb, estado, capacidade="128GB")
    assert r.conteudo["etapa"] != "uso"


async def test_condicoes_no_tom_da_loja() -> None:
    amb = await criar_ambiente(ITENS_ROSA)
    r = await _consultar_com(amb, EstadoAtendimento(**LOJA_DESCONTRAIDA), capacidade="256GB")
    assert r.conteudo["texto_pronto"] == (
        "Tenho o iPhone 15 256GB rosa nas condições novo e seminovo. Vai de novo ou seminovo? ✨"
    )
    r = await _consultar_com(amb, EstadoAtendimento(**LOJA_FORMAL), capacidade="256GB")
    assert r.conteudo["texto_pronto"].endswith(" Prefere o aparelho novo ou o seminovo?")


async def test_cores_no_tom_da_loja() -> None:
    amb = await criar_ambiente(ITENS_CORES)
    r = await _consultar_com(
        amb, EstadoAtendimento(**LOJA_DESCONTRAIDA), capacidade="128GB", condicao="novo"
    )
    assert r.conteudo["etapa"] == "cores"
    assert r.conteudo["texto_pronto"].endswith("\nE a cor, qual curtiu mais? 🎨")


async def test_capacidades_no_tom_da_loja_trazem_a_pergunta_pronta() -> None:
    amb = await criar_ambiente(ITENS_CORES + [item("N15-256", "iPhone 15", 256, "Black", 5000)])
    r = await _consultar_com(amb, EstadoAtendimento(**LOJA_DESCONTRAIDA))
    assert r.conteudo["etapa"] == "capacidades"
    assert r.conteudo["pergunta_pronta"] == "Qual capacidade você quer? 📱"
    # sem perfil, a etapa continua so com a instrucao
    r = await _consultar(amb)
    assert "pergunta_pronta" not in r.conteudo


async def test_consultivo_pergunta_o_uso_na_primeira_consulta_mesmo_com_a_capacidade_dita() -> None:
    """Revisao da rodada 1 do PR 487 (caso de 2026-12-16): "quanto ta o iphone 16 pro max de 256?"
    chega com a capacidade e o uso nunca era perguntado; no fim o `consultar_preco` bloqueava no
    uso. Decisao: a primeira consulta do consultivo pergunta o uso, a escolha ja dita fica na
    ficha e a qualificacao segue de onde estava, sem pedir o uso de novo."""
    itens = [
        item("N-ROSA", "iPhone 15", 256, "Pink", 5000, qtd=2),
        item("N-PRETO", "iPhone 15", 256, "Black", 5000, qtd=2),
        item("S-PRETO", "iPhone 15", 256, "Black", 4000, qtd=1, condicao=SEMI, bateria=90),
        item("S-ROSA", "iPhone 15", 256, "Pink", 4100, qtd=1, condicao=SEMI, bateria=88),
    ]
    amb = await criar_ambiente(itens)
    amb = replace(amb, ctx=replace(amb.ctx, ritmo=Ritmo.CONSULTIVO))
    primeira = await _consultar(amb, capacidade="256GB")
    assert primeira.conteudo["etapa"] == "uso"
    assert primeira.conteudo["confirmado"] is False
    assert primeira.estado.uso_perguntado is True
    assert primeira.estado.ficha.interesse.capacidade is not None  # a escolha ja dita fica guardada

    condicoes = await _consultar(amb, primeira.estado, capacidade="256GB")
    assert condicoes.conteudo["etapa"] == "condicoes"
    cores = await _consultar(amb, condicoes.estado, capacidade="256GB", condicao="seminovo")
    assert cores.conteudo["etapa"] == "cores"
    final = await _consultar(
        amb, cores.estado, capacidade="256GB", condicao="seminovo", cor="Black"
    )
    assert final.conteudo.get("etapa") != "uso"
    assert final.conteudo["confirmado"] is True


_ITENS_16_PRO_MAX = [
    item("N-BRANCO", "iPhone 16 Pro Max", 256, "White Titanium", 8000, qtd=2),
    item("S-BRANCO", "iPhone 16 Pro Max", 256, "White Titanium", 5500, condicao=SEMI, bateria=90),
    item("S-PRETO", "iPhone 16 Pro Max", 256, "Black Titanium", 5400, condicao=SEMI, bateria=88),
    item("S-AREIA", "iPhone 16 Pro Max", 256, "Desert Titanium", 5450, condicao=SEMI),
]


async def _consultivo(itens: list[Any]) -> Ambiente:
    amb = await criar_ambiente(itens)
    return replace(amb, ctx=replace(amb.ctx, ritmo=Ritmo.CONSULTIVO))


async def test_consultivo_bateria_pedida_na_primeira_consulta_nao_vira_pergunta_do_uso() -> None:
    """Revisao da rodada 2 do PR 487: no consultivo, "o seminovo tem quanto de bateria?" na
    primeira mensagem ficava sem resposta (a etapa uso engolia a bateria por cor). A resposta sai
    agora; o uso fica para a consulta seguinte."""
    amb = await _consultivo(_ITENS_16_PRO_MAX)
    r = await _consultar(
        amb, modelo="iPhone 16 Pro Max", capacidade="256GB", condicao="seminovo", ver_bateria=True
    )
    assert r.conteudo.get("etapa") != "uso"
    assert r.conteudo.get("baterias_por_cor")
    assert r.estado.uso_perguntado is False
    seguinte = await _consultar(amb, r.estado, modelo="iPhone 16 Pro Max", capacidade="256GB")
    assert seguinte.conteudo["etapa"] == "uso"


async def test_consultivo_aviso_de_condicao_na_primeira_consulta_chega_ao_cliente() -> None:
    so_novos = [i for i in ITENS_CORES if i.condicao is not Condicao.SEMINOVO]
    amb = await _consultivo(so_novos)
    r = await _consultar(amb, condicao="seminovo")
    assert r.conteudo.get("etapa") != "uso"
    assert "não há seminovo" in _tudo(r)
    assert r.estado.uso_perguntado is False


async def test_consultivo_aviso_de_capacidade_na_primeira_consulta_chega_ao_cliente() -> None:
    amb = await _consultivo(ITENS_CORES)
    r = await _consultar(amb, capacidade="512GB")
    assert r.conteudo.get("etapa") != "uso"
    assert "não há 512gb" in _tudo(r)
    assert r.estado.uso_perguntado is False


async def test_consultivo_aviso_de_cor_na_primeira_consulta_chega_ao_cliente() -> None:
    amb = await _consultivo(ITENS_CORES)
    r = await _consultar(amb, cor="Verde")
    assert r.conteudo.get("etapa") != "uso"
    assert "não há a cor" in _tudo(r)
    assert r.estado.uso_perguntado is False


async def test_consultivo_pergunta_o_uso_mesmo_com_condicao_e_cor_ditas() -> None:
    amb = await criar_ambiente(ITENS_CORES)
    amb = replace(amb, ctx=replace(amb.ctx, ritmo=Ritmo.CONSULTIVO))
    r = await _consultar(amb, capacidade="128GB", condicao="novo", cor="Pink")
    assert r.conteudo["etapa"] == "uso"
    assert r.estado.ficha.interesse.cor is not None
    r2 = await _consultar(amb, r.estado, capacidade="128GB", condicao="novo", cor="Pink")
    assert r2.conteudo.get("etapa") != "uso"
    assert r2.conteudo["confirmado"] is True


async def test_consultivo_uso_perguntado_pelo_preco_nao_volta_no_estoque() -> None:
    amb = await criar_ambiente(ITENS_CORES)
    amb = replace(amb, ctx=replace(amb.ctx, ritmo=Ritmo.CONSULTIVO))
    p = await amb.rodar("consultar_preco", {"modelo": "iPhone 15"}, VAZIO)
    assert p.conteudo["faltam"] == ["uso"]
    r = await _consultar(amb, p.estado, capacidade="128GB")
    assert r.conteudo["etapa"] != "uso"
