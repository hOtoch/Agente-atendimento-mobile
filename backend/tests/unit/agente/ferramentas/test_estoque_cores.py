"""consultar_estoque (#252, spec 011): cor limpa, "mais N", lista a pedido, equivalente por nivel.

O teste da tela: a IA mandou "sem cor informada", 8 a 10 cores numa mensagem so e "a consulta ao
estoque apresentou um erro". Aqui o codigo decide o que a IA recebe.
"""

from __future__ import annotations

import json
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from app.application.config.modelos import LinhaEstoqueLocal
from app.domain.estoque import ItemEstoque
from tests.unit.application.agente.apoio_ferramentas import Ambiente, criar_ambiente, item

VAZIO = EstadoAtendimento()


async def _ambiente(itens: list[ItemEstoque]) -> Ambiente:
    amb = await criar_ambiente(itens)
    linhas = [
        LinhaEstoqueLocal(
            i.sku, i.modelo, i.capacidade, i.cor or "", i.condicao, i.preco_pix, i.quantidade, None
        )
        for i in itens
    ]
    await amb.casos.estoque.substituir(amb.loja_id, linhas)
    return amb


async def _consultar(amb: Ambiente, **entrada: Any) -> ResultadoFerramenta:
    base = {"modelo": "iPhone 16", "capacidade": None, "cor": None}
    r = await amb.rodar("consultar_estoque", {**base, **entrada}, VAZIO)
    assert not r.erro, r.conteudo
    return r


# --- cor unificada -----------------------------------------------------------------------------


async def test_desert_e_desert_titanium_viram_uma_cor_com_as_unidades_somadas() -> None:
    itens = [
        item("A", "iPhone 16 Pro", 256, "Desert Titanium", 8000, qtd=3),
        item("B", "iPhone 16 Pro", 256, "Desert", 8000, qtd=4),
        item("C", "iPhone 16 Pro", 256, "Black Titanium", 8000, qtd=5),
    ]
    amb = await _ambiente(itens)
    c = (await _consultar(amb, modelo="iPhone 16 Pro", capacidade="256GB")).conteudo
    assert c["etapa"] == "cores"
    por_cor = {x["cor"]: x["unidades"] for x in c["cores"]}
    assert por_cor == {"Desert Titanium": 7, "Black Titanium": 5}


# --- cor nao informada -------------------------------------------------------------------------


async def test_unidade_sem_cor_nao_vira_opcao_so_a_preta_aparece() -> None:
    itens = [
        item("A", "iPhone 16", 128, "não informada", 4800, qtd=4),
        item("B", "iPhone 16", 128, "Black", 4800, qtd=2),
    ]
    amb = await _ambiente(itens)
    c = (await _consultar(amb, capacidade="128GB")).conteudo
    assert [x["cor"] for x in c["cores"]] == ["preto"]
    assert "informada" not in json.dumps(c, ensure_ascii=False).lower()


async def test_sem_cor_vazia_tambem_nao_vira_opcao() -> None:
    itens = [
        item("A", "iPhone 16", 128, "", 4800, qtd=4),
        item("B", "iPhone 16", 128, "Black", 4800, qtd=2),
        item("C", "iPhone 16", 128, "White", 4800, qtd=2),
    ]
    amb = await _ambiente(itens)
    c = (await _consultar(amb, capacidade="128GB")).conteudo
    assert sorted(x["cor"] for x in c["cores"]) == ["branco", "preto"]


async def test_so_sem_cor_na_capacidade_diz_cor_a_confirmar_com_o_vendedor() -> None:
    amb = await _ambiente([item("A", "iPhone 16", 128, "não informada", 4800, qtd=4)])
    c = (await _consultar(amb, capacidade="128GB")).conteudo
    assert c["cor_a_confirmar"] is True
    assert "cor a confirmar com o vendedor" in c["instrucao_cor"]
    assert "informada" not in json.dumps(c["instrucao_cor"]).lower()


async def test_so_sem_cor_com_mais_de_uma_unidade_nao_lista_cor_nenhuma() -> None:
    itens = [
        item("A", "iPhone 16", 128, "não informada", 4800, qtd=4),
        item("B", "iPhone 16", 128, "", 4800, qtd=2),
    ]
    amb = await _ambiente(itens)
    c = (await _consultar(amb, capacidade="128GB")).conteudo
    assert c["cor_a_confirmar"] is True
    assert "cor a confirmar com o vendedor" in c["instrucao_cor"]
    assert [o.get("cor") for o in c.get("opcoes", [])] in ([], [None, None])
    assert "informada" not in json.dumps(c, ensure_ascii=False).lower()


# --- mais de 3 cores ---------------------------------------------------------------------------

_OITO = ["Black", "White", "Pink", "Teal", "Ultramarine", "Vermelho", "Amarelo", "Cinza"]


def _oito_cores() -> list[ItemEstoque]:
    return [
        item(f"C-{cor}", "iPhone 16", 128, cor, 4800, qtd=10 - n) for n, cor in enumerate(_OITO)
    ]


async def test_oito_cores_mostram_3_e_a_contagem_sem_nomear_as_outras() -> None:
    amb = await _ambiente(_oito_cores())
    c = (await _consultar(amb, capacidade="128GB")).conteudo
    assert c["etapa"] == "cores"
    assert [x["cor"] for x in c["cores"]] == ["preto", "branco", "rosa"]  # as de mais unidades
    assert c["outras_cores"] == 5
    assert "outras" not in c
    corpo = json.dumps(c, ensure_ascii=False)
    for escondida in _OITO[3:]:
        assert escondida not in corpo
    assert "mais 5 cores" in c["mensagem"] and "quer que eu mande" in c["mensagem"]


async def test_todas_as_cores_devolve_as_oito() -> None:
    amb = await _ambiente(_oito_cores())
    c = (await _consultar(amb, capacidade="128GB", todas_as_cores=True)).conteudo
    # em portugues ao cliente; nome proprio da Apple (Teal, Ultramarine) fica como esta
    esperado = ["preto", "branco", "rosa", "Teal", "Ultramarine", "vermelho", "amarelo", "cinza"]
    assert [x["cor"] for x in c["cores"]] == esperado
    assert "outras_cores" not in c
    assert "3 opções" not in c["instrucao"]


async def test_ate_3_cores_nao_traz_outras_cores() -> None:
    amb = await _ambiente(_oito_cores()[:3])
    c = (await _consultar(amb, capacidade="128GB")).conteudo
    assert len(c["cores"]) == 3
    assert "outras_cores" not in c


async def test_todas_as_cores_falso_e_o_padrao() -> None:
    amb = await _ambiente(_oito_cores())
    c = (await _consultar(amb, capacidade="128GB", todas_as_cores=False)).conteudo
    assert c["outras_cores"] == 5


async def test_mensagem_orienta_usar_todas_as_cores_quando_o_cliente_pede_as_outras() -> None:
    amb = await _ambiente(_oito_cores())
    c = (await _consultar(amb, capacidade="128GB")).conteudo
    assert "todas_as_cores" in c["mensagem"]


# --- capacidades: mesma regra -----------------------------------------------------------------


async def test_capacidades_mostram_3_e_a_contagem() -> None:
    itens = [item(f"S-{gb}", "iPhone 16", gb, "Black", 5000, qtd=5) for gb in (128, 256, 512, 1024)]
    amb = await _ambiente(itens)
    c = (await _consultar(amb)).conteudo
    assert [x["capacidade"] for x in c["capacidades"]] == ["128GB", "256GB", "512GB"]
    assert c["outras_capacidades"] == 1
    assert "outras" not in c
    assert "1TB" not in json.dumps(c, ensure_ascii=False)


# --- equivalente por nivel (#248) -------------------------------------------------------------


async def test_s24_fora_do_estoque_sem_aparelho_topo_nao_sugere_e_manda_perguntar_o_orcamento() -> (
    None
):
    amb = await _ambiente([item("I16", "iPhone 16", 128, "Black", 4800, qtd=2)])
    c = (await _consultar(amb, modelo="Samsung S24")).conteudo
    assert c["nao_tem"] is True
    assert c["equivalentes"] == []
    assert "orçamento" in c["instrucao"]
    assert "vendedor" not in c["instrucao"]


async def test_equivalente_so_do_mesmo_nivel() -> None:
    itens = [
        item("P16", "iPhone 16 Pro", 256, "Black Titanium", 8000, qtd=2),
        item("I11", "iPhone 11", 128, "Black", 2000, qtd=2),
    ]
    amb = await _ambiente(itens)
    c = (await _consultar(amb, modelo="Samsung S24")).conteudo
    assert [e["modelo"] for e in c["equivalentes"]] == ["iPhone 16 Pro"]
    assert "orçamento" not in c["instrucao"]
