"""`registrar_usado`: estimativa da troca e diferenca a pagar na hora (spec 010, T4).

Caso do dono (2026-12-05, PRD 010): cliente de giria trocando o 13 ficou 7 mensagens sem valor, e o
cliente com tudo na 1a mensagem nao recebeu o valor da troca. Com modelo e capacidade do usado o
codigo ja estima ("ate R$ X" ou o valor), e com o preco do aparelho conhecido calcula a diferenca.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from app.application.agente.acordo import destacar
from app.application.agente.estado import EstadoAtendimento
from app.application.config.entradas import EntradaLinhaTroca
from app.domain.ficha import Ficha
from app.domain.pagamento import PixDinheiro, calcular_pagamento, parcela_ate
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho
from tests.unit.application.agente.apoio_ferramentas import Ambiente, criar_ambiente, item

ITENS = [
    item("IP16-128-PRETO", "iPhone 16", 128, "Preto", 5000),
    item("IP15-128-ROSA", "iPhone 15", 128, "Rosa", 4199),
    item("IP15-128-PRETO", "iPhone 15", 128, "Preto", 4199),
    item("IP15-256-PRETO", "iPhone 15", 256, "Preto", 4800),
    item("IP11-64-PRETO", "iPhone 11", 64, "Preto", 1000),
]
USADO_13 = {"tem_troca": True, "modelo": "iPhone 13", "capacidade": "128GB"}
COMPLETO = {
    **USADO_13,
    "tela_danificada": False,
    "traseira_danificada": False,
    "carcaca_marcada": False,
    "bateria_pct": 90,
}


def _linha(modelo: str, capacidade: int, valor: int) -> EntradaLinhaTroca:
    return EntradaLinhaTroca(
        marca="Apple",
        modelo=modelo,
        capacidade_gb=capacidade,
        valor_sem_detalhes=Decimal(valor),
        desconto_tela=Decimal(380),
        desconto_tela_sem=False,
        desconto_traseira=Decimal(200),
        desconto_traseira_sem=False,
        desconto_carcaca=Decimal(150),
        desconto_carcaca_sem=False,
        desconto_bateria=Decimal(100),
        desconto_bateria_sem=False,
        limite_bateria_pct=80,
    )


async def _amb(*linhas: EntradaLinhaTroca) -> Ambiente:
    amb = await criar_ambiente(ITENS)
    await amb.casos.atualizar_troca(amb.loja_id, linhas or (_linha("iPhone 13", 128, 2000),))
    return amb


def _estado_com_aparelho(sku: str | None = "IP16-128-PRETO", **interesse: Any) -> EstadoAtendimento:
    campos: dict[str, Any] = {
        "modelo": ModeloAparelho.de("iPhone 16"),
        "capacidade": None,
        "sku_estoque_confirmado": sku,
        **interesse,
    }
    return EstadoAtendimento(ficha=Ficha().com_interesse(**campos))


async def _pix_e_parcela(amb: Ambiente, preco: int, troca: int) -> tuple[Dinheiro, Any]:
    cfg = await amb.casos.obter_preco(amb.loja_id)
    taxas = await amb.casos.obter_taxas(amb.loja_id)
    assert cfg is not None
    zero = Dinheiro.zero()
    proposta = calcular_pagamento(
        Dinheiro(Decimal(preco)), zero, Dinheiro(Decimal(troca)), PixDinheiro(), cfg.regras, taxas
    )
    base = (Dinheiro(Decimal(preco)) - Dinheiro(Decimal(troca))).nao_negativo()
    return proposta.total_pago, parcela_ate(base, cfg.regras, taxas)


async def test_estimativa_ate_com_modelo_e_capacidade() -> None:
    amb = await _amb()
    r = await amb.rodar("registrar_usado", USADO_13, EstadoAtendimento())
    assert not r.erro, r.conteudo
    est = r.conteudo["estimativa_troca"]
    assert est["tipo"] == "ate"
    assert est["valor"] == "R$ 2.000,00"
    assert est["diferenca"] is None  # o aparelho desejado ainda nao esta definido
    texto = est["texto_pronto"]
    assert "até" in texto and "R$ 2.000,00" in texto
    assert "pré-análise" in texto and "loja" in texto
    # a proxima pergunta do estado vai junto, a mesma que a ferramenta ja devolve
    assert r.conteudo["proxima_pergunta"]
    assert texto.endswith(r.conteudo["proxima_pergunta"])


async def test_estimativa_pergunta_a_tela_quando_o_aparelho_esta_definido() -> None:
    amb = await _amb()
    estado = _estado_com_aparelho(capacidade=Capacidade(128))
    r = await amb.rodar("registrar_usado", USADO_13, estado)
    assert r.conteudo["estimativa_troca"]["texto_pronto"].endswith(
        "A tela dele está trincada ou com algum dano?"
    )


async def test_estimativa_ate_desconta_o_que_ja_foi_contado() -> None:
    amb = await _amb()
    r = await amb.rodar(
        "registrar_usado", {**USADO_13, "tela_danificada": True}, EstadoAtendimento()
    )
    est = r.conteudo["estimativa_troca"]
    assert est["tipo"] == "ate"
    assert est["valor"] == "R$ 1.620,00"


async def test_estimativa_completa_sem_data_nem_pagamento() -> None:
    amb = await _amb()
    r = await amb.rodar("registrar_usado", COMPLETO, EstadoAtendimento())
    est = r.conteudo["estimativa_troca"]
    assert est["tipo"] == "estimado"
    assert est["valor"] == "R$ 2.000,00"
    texto = est["texto_pronto"]
    assert "R$ 2.000,00" in texto
    assert "pré-análise" in texto
    assert "até" not in texto.lower().split("pré-análise")[0]


async def test_estimativa_completa_com_defeito_desconta() -> None:
    amb = await _amb()
    r = await amb.rodar(
        "registrar_usado",
        {**COMPLETO, "tela_danificada": True, "bateria_pct": 79},
        EstadoAtendimento(),
    )
    est = r.conteudo["estimativa_troca"]
    assert est["tipo"] == "estimado"
    assert est["valor"] == "R$ 1.520,00"


async def test_diferenca_com_preco_conhecido() -> None:
    amb = await _amb()
    r = await amb.rodar(
        "registrar_usado", {**USADO_13, "tela_danificada": True}, _estado_com_aparelho()
    )
    est = r.conteudo["estimativa_troca"]
    assert est["valor"] == "R$ 1.620,00"
    pix, parcela = await _pix_e_parcela(amb, 5000, 1620)
    assert parcela is not None
    dif = est["diferenca"]
    assert dif["pix"] == str(pix)
    assert dif["parcelas"] == parcela.parcelas
    assert dif["valor_parcela"] == str(parcela.valor_parcela)
    texto = est["texto_pronto"]
    assert str(pix) in texto
    # troca em "ate" (estado incompleto): a diferenca tambem e estimativa (PRD 010 §3)
    assert f"{parcela.parcelas}x a partir de {parcela.valor_parcela}" in texto


async def test_diferenca_com_produto_definido_de_preco_unico() -> None:
    """Sem SKU confirmado, mas o modelo tem uma capacidade e um preco so: o preco e conhecido."""
    amb = await _amb()
    estado = EstadoAtendimento(
        ficha=Ficha().com_interesse(
            modelo=ModeloAparelho.de("iPhone 16"), capacidade=None, sku_estoque_confirmado=None
        )
    )
    r = await amb.rodar("registrar_usado", USADO_13, estado)
    pix, _ = await _pix_e_parcela(amb, 5000, 2000)
    assert r.conteudo["estimativa_troca"]["diferenca"]["pix"] == str(pix)


async def test_sem_preco_unico_nao_ha_diferenca() -> None:
    """iPhone 15 tem 128GB e 256GB com precos diferentes e nada confirmado: sem diferenca."""
    amb = await _amb()
    estado = EstadoAtendimento(
        ficha=Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 15"), capacidade=None)
    )
    r = await amb.rodar("registrar_usado", USADO_13, estado)
    assert r.conteudo["estimativa_troca"]["diferenca"] is None


async def test_troca_maior_que_o_aparelho_diferenca_zero() -> None:
    amb = await _amb(_linha("iPhone 13", 128, 2000))
    estado = _estado_com_aparelho(
        sku="IP11-64-PRETO", modelo=ModeloAparelho.de("iPhone 11"), capacidade=None
    )
    r = await amb.rodar("registrar_usado", COMPLETO, estado)
    est = r.conteudo["estimativa_troca"]
    assert est["valor"] == "R$ 2.000,00"  # maior que o aparelho de R$ 1.000
    dif = est["diferenca"]
    assert dif["pix"] == str(Dinheiro.zero())
    assert dif["parcelas"] is None and dif["valor_parcela"] is None
    assert "cobre" in est["texto_pronto"]
    assert "-" not in est["texto_pronto"].replace("pré-análise", "")


async def test_fora_da_tabela_sem_estimativa() -> None:
    amb = await _amb()
    r = await amb.rodar(
        "registrar_usado",
        {"tem_troca": True, "modelo": "iPhone 14", "capacidade": "128GB"},
        EstadoAtendimento(),
    )
    assert "estimativa_troca" not in r.conteudo
    assert r.conteudo["troca"]["status"] == "nao_aceito"


async def test_avaliacao_na_loja_sem_estimativa() -> None:
    """Peca trocada: o valor sai na loja, sem estimativa (comportamento atual)."""
    amb = await _amb()
    r = await amb.rodar("registrar_usado", {**USADO_13, "peca_trocada": True}, EstadoAtendimento())
    assert "estimativa_troca" not in r.conteudo
    assert r.estado.ficha.tem_troca is True


async def test_so_modelo_sem_capacidade_sem_estimativa() -> None:
    amb = await _amb()
    r = await amb.rodar(
        "registrar_usado", {"tem_troca": True, "modelo": "iPhone 13"}, EstadoAtendimento()
    )
    assert "estimativa_troca" not in r.conteudo


async def test_sem_troca_sem_estimativa() -> None:
    amb = await _amb()
    r = await amb.rodar("registrar_usado", {"tem_troca": False}, EstadoAtendimento())
    assert "estimativa_troca" not in r.conteudo


async def test_texto_leve_e_formal() -> None:
    amb = await _amb()
    formal = _estado_com_aparelho()
    leve = replace(formal, registro_cliente="informal")
    entrada = {**USADO_13, "tela_danificada": True}
    texto_formal = (await amb.rodar("registrar_usado", entrada, formal)).conteudo[
        "estimativa_troca"
    ]["texto_pronto"]
    texto_leve = (await amb.rodar("registrar_usado", entrada, leve)).conteudo["estimativa_troca"][
        "texto_pronto"
    ]
    assert "à vista no Pix" in texto_formal
    assert "à vista" not in texto_leve and "no Pix ou " in texto_leve
    assert len(texto_leve) < len(texto_formal)


@pytest.mark.parametrize("registro", [None, "informal"])
async def test_diferenca_com_estado_incompleto_e_a_partir_de(registro: str | None) -> None:
    """Revisao do PR #241 (rodada 1), PRD 010 §3: com a troca em "ate", a diferenca tambem e
    estimativa ("a partir de"), nos dois tons."""
    amb = await _amb()
    estado = _estado_com_aparelho()
    if registro is not None:
        estado = replace(estado, registro_cliente=registro)
    r = await amb.rodar("registrar_usado", {**USADO_13, "tela_danificada": True}, estado)
    est = r.conteudo["estimativa_troca"]
    assert est["tipo"] == "ate"
    pix, _ = await _pix_e_parcela(amb, 5000, 1620)
    assert f"a partir de {destacar(str(pix))}" in est["texto_pronto"]


async def test_diferenca_com_estado_completo_e_valor_fechado() -> None:
    amb = await _amb()
    r = await amb.rodar("registrar_usado", COMPLETO, _estado_com_aparelho())
    est = r.conteudo["estimativa_troca"]
    assert est["tipo"] == "estimado"
    assert "a partir de" not in est["texto_pronto"]
