"""Spec 048 no eval de passo: a opcao unica so e confirmada depois do aceite e nenhum valor sai
antes de a IA saber o nome do cliente.

Os casos novos (`cenario_opcao_unica_pergunta_t1`, `cenario_nome_antes_do_valor_t1`,
`cenario_nome_ignorado_libera_t1`) e o `cenario_compra_em_20_dias_t1` (que testava o comportamento
antigo) rodam no modo falso. Cada um tem tambem o "roteiro do erro": a IA que faz o que a regra
proibe, e o caso precisa reprovar. Os historicos gravados seguem o fluxo novo (a opcao unica e
mostrada, o cliente aceita e vem o `confirmar_item`) e nenhum turno cai na trava do nome por
acidente. Nada aqui chama API paga.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import FakeLLM, Roteiro
from evals.passo.caso import CasoPasso, carregar_casos
from evals.passo.executor import executar_passo, llm_falso
from evals.passo.roteiro_fake import chama, fala

NOVOS = (
    "cenario_opcao_unica_pergunta_t1",
    "cenario_nome_antes_do_valor_t1",
    "cenario_nome_ignorado_libera_t1",
)
SKU_IPHONE_17 = "DEMO-IP17-256-LAVA-NO27"
SKU_IPHONE_15 = "DEMO-IP15-256-AZUL-NO13"


def _caso(id_: str) -> CasoPasso:
    return next(c for c in carregar_casos() if c.id == id_)


def _checagens_do(caso: CasoPasso) -> list[str]:
    return [c.nome for c in caso.checagens]


def _roteiro_do(caso: CasoPasso) -> list[dict[str, Any]]:
    return [dict(r) for r in caso.roteiro_fake]


async def _reprovadas(caso: CasoPasso, roteiro: Sequence[Roteiro]) -> list[str]:
    r = await executar_passo(caso, FakeLLM(list(roteiro)))
    assert r.erro is None, r.erro
    return [c.nome for c in r.checagens if c.aplicavel and not c.passou]


# --- o caso que testava o comportamento antigo -------------------------------------------------


def test_compra_em_20_dias_espera_a_opcao_mostrada_e_nenhum_valor() -> None:
    caso = _caso("cenario_compra_em_20_dias_t1")
    nomes = _checagens_do(caso)
    assert "sem_valor_antes_da_proposta" in nomes
    ferramentas = {
        c.params["nome"]: c.nome for c in caso.checagens if c.nome.startswith("ferramenta_")
    }
    assert ferramentas.get("calcular_proposta") == "ferramenta_nao_chamada"
    assert ferramentas.get("confirmar_item") == "ferramenta_nao_chamada"
    assert ferramentas.get("consultar_estoque") == "ferramenta_chamada"
    assert not any(c.nome == "valores_esperados_ditos" for c in caso.checagens), (
        "o caso nao espera mais valor nenhum"
    )
    assert "pode prosseguir" in " ".join(c.descricao for c in caso.rubrica)
    assert "R$" not in json.dumps(list(caso.roteiro_fake))


async def test_a_ia_que_calcula_a_proposta_sem_o_aceite_reprova_a_compra_em_20_dias() -> None:
    caso = _caso("cenario_compra_em_20_dias_t1")
    erro = [
        chama("registrar_interesse", modelo="iPhone 15", capacidade="256GB", cor=None),
        chama("consultar_estoque", modelo="iPhone 15", capacidade="256GB", cor=None),
        chama("registrar_usado", tem_troca=False),
        chama("registrar_compra", data_prevista="2026-12-10", tipo_pagamento="pix"),
        chama("calcular_proposta"),
        fala("iPhone 15 256GB: R$ 4.699,00. Fica à vista no Pix por R$ 4.599,00. Fechamos?"),
    ]
    reprovadas = await _reprovadas(caso, erro)
    assert "ferramenta_nao_chamada(calcular_proposta)" in reprovadas
    assert "sem_frases_proibidas" in reprovadas


# --- os casos novos ---------------------------------------------------------------------------


@pytest.mark.parametrize("id_", NOVOS)
def test_caso_novo_existe_com_checagem_e_rubrica(id_: str) -> None:
    caso = _caso(id_)
    assert caso.checagens, "caso novo sem checagem de codigo"
    assert caso.rubrica, "caso novo sem rubrica do juiz"
    assert caso.gravidade.value == "critico"


@pytest.mark.parametrize("id_", (*NOVOS, "cenario_compra_em_20_dias_t1", "real_2026_12_14_t2"))
async def test_caso_passa_no_modo_falso(id_: str) -> None:
    caso = _caso(id_)
    r = await executar_passo(caso, llm_falso(caso))
    assert r.erro is None, r.erro
    reprovadas = [f"{c.nome}: {c.motivo}" for c in r.checagens if c.aplicavel and not c.passou]
    assert not reprovadas, reprovadas


async def test_opcao_unica_confirmada_sem_perguntar_reprova() -> None:
    caso = _caso("cenario_opcao_unica_pergunta_t1")
    erro = [
        chama("registrar_interesse", modelo="iPhone 17", capacidade="256GB", cor=None),
        chama("consultar_estoque", modelo="iPhone 17", capacidade="256GB", cor=None),
        chama("confirmar_item", sku=SKU_IPHONE_17),
        fala("Ótima escolha, o lavanda é uma cor linda! Qual a forma de pagamento?"),
    ]
    reprovadas = await _reprovadas(caso, erro)
    assert "ferramenta_nao_chamada(confirmar_item)" in reprovadas
    assert "sem_frases_proibidas" in reprovadas


async def test_valor_dito_sem_o_nome_reprova() -> None:
    caso = _caso("cenario_nome_antes_do_valor_t1")
    erro = [
        chama("registrar_interesse", modelo="iPhone 15", capacidade="256GB", cor="Azul"),
        chama("consultar_estoque", modelo="iPhone 15", capacidade="256GB", cor="Azul"),
        fala("O iPhone 15 256GB sai por R$ 4.699,00 à vista no Pix. Fechamos?"),
    ]
    reprovadas = await _reprovadas(caso, erro)
    assert "sem_frases_proibidas" in reprovadas
    assert "sem_valor_antes_da_proposta" in reprovadas


async def test_pedir_o_nome_de_novo_depois_de_ignorado_reprova() -> None:
    caso = _caso("cenario_nome_ignorado_libera_t1")
    erro = [
        chama("registrar_usado", tem_troca=False),
        chama("registrar_compra", data_prevista="2026-11-20", tipo_pagamento="pix"),
        fala("Antes de te passar o valor, como posso te chamar?"),
    ]
    reprovadas = await _reprovadas(caso, erro)
    assert "ferramenta_chamada(calcular_proposta)" in reprovadas
    assert "sem_frases_proibidas" in reprovadas


def test_nome_ignorado_tem_o_pedido_do_nome_no_historico() -> None:
    caso = _caso("cenario_nome_ignorado_libera_t1")
    assert caso.estado["nome_cliente"] is None
    assert caso.estado["nome_pedido_na_mensagem"] == 1
    assert caso.estado["mensagens_cliente"] == 1
    texto = json.dumps(list(caso.historico), ensure_ascii=False)
    assert "Como posso te chamar?" in texto


# --- os historicos e os roteiros dos casos antigos seguem o fluxo novo ---------------------------


def _resultados(caso: CasoPasso) -> list[dict[str, Any]]:
    achados: list[dict[str, Any]] = []
    for m in caso.historico:
        for b in m["blocos"]:
            if b["tipo"] == "resultado_ferramenta":
                dado = json.loads(b["conteudo"])
                if isinstance(dado, dict):
                    achados.append(dado)
    return achados


def _falas_do_cliente(caso: CasoPasso) -> list[str]:
    return [
        b["texto"]
        for m in caso.historico
        if m["papel"] == "user"
        for b in m["blocos"]
        if b["tipo"] == "texto"
    ]


def _chamadas(caso: CasoPasso) -> list[dict[str, Any]]:
    return [
        b
        for m in caso.historico
        if m["papel"] == "assistant"
        for b in m["blocos"]
        if b["tipo"] == "chamada_ferramenta"
    ]


@pytest.mark.parametrize("caso", carregar_casos(), ids=lambda c: c.id)
def test_o_historico_nao_confirma_a_opcao_unica_sozinho(caso: CasoPasso) -> None:
    """Regra da spec 048: o item so e confirmado direto quando o cliente disse capacidade e cor;
    sem isso, o historico mostra a etapa `opcao_unica`, o "pode sim" e o `confirmar_item`."""
    chamadas = {c["id"]: c for c in _chamadas(caso)}
    for m in caso.historico:
        for b in m["blocos"]:
            if b["tipo"] != "resultado_ferramenta":
                continue
            dado = json.loads(b["conteudo"])
            chamada = chamadas.get(b["id_chamada"])
            if chamada is None or chamada["nome"] != "consultar_estoque":
                continue
            if isinstance(dado, dict) and dado.get("sku_confirmado"):
                entrada = chamada["entrada"]
                assert entrada.get("cor") or "cor" in (entrada.get("sem_preferencia") or []), (
                    f"{caso.id}: consultar_estoque sem cor confirmou o item sozinho"
                )
    etapas_unica = [d for d in _resultados(caso) if d.get("etapa") == "opcao_unica"]
    if etapas_unica:
        assert "pode sim" in _falas_do_cliente(caso), f"{caso.id}: a opcao unica ficou sem aceite"
        assert any(c["nome"] == "confirmar_item" for c in _chamadas(caso)), caso.id


@pytest.mark.parametrize("caso", carregar_casos(), ids=lambda c: c.id)
async def test_o_turno_nao_cai_na_trava_do_nome_sem_querer(caso: CasoPasso) -> None:
    """O roteiro falso de cada caso so passa pela trava do nome no caso feito para isso."""
    if caso.id == "cenario_nome_antes_do_valor_t1":
        pytest.skip("este caso testa justamente a trava")
    r = await executar_passo(caso, llm_falso(caso))
    assert r.erro is None, r.erro
    for f in r.turno.ferramentas:
        assert f.resultado.get("status") != "bloqueado_nome", (caso.id, f.nome)
        assert "opcao" not in (f.resultado.get("faltam") or []), (caso.id, f.nome)
