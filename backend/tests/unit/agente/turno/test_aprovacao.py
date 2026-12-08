"""Gancho `aprovacao`: item escolhido neste turno sem elogio na resposta ganha um, do codigo.

6a rodada real (2026-12-01): "A única opção disponível é o iPhone 14 seminovo de 256GB, na cor
roxa..." depois de o cliente escolher; o juiz reprovou a aprovacao da escolha.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, aprovacao, ganchos_padrao
from app.application.config.modelos import PerfilLoja

ITEM_14 = {
    "sku": "IP14-256-ROXO",
    "modelo": "iPhone 14",
    "capacidade": "256GB",
    "cor": "Roxo",
    "condicao": "seminovo",
    "bateria_pct": 94,
}
DESCREVE = "A única opção é o iPhone 14 seminovo de 256GB. Você vai dar um usado na troca?"


def _ctx() -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja("Loja Demo", "", "Rua A, 1", {}, ""),
        textos=("quero o de 256",),
        hoje=date(2026, 11, 20),
        agora=datetime(2026, 11, 20, 13, 0, tzinfo=UTC),
    )


async def _rodar(
    texto: str, resultados: list[dict[str, Any]], estado: EstadoAtendimento | None = None
) -> str:
    saida = await aprovacao.processar(_ctx(), estado or EstadoAtendimento(), texto, resultados)
    return saida.texto


async def _rodar_com_fala(fala: str, texto: str, resultados: list[dict[str, Any]]) -> str:
    saida = await aprovacao.processar(
        replace(_ctx(), textos=(fala,)), EstadoAtendimento(), texto, resultados
    )
    return saida.texto


def _confirmar(item: dict[str, Any] = ITEM_14, *, erro: bool = False) -> dict[str, Any]:
    saida = {"erro": "x"} if erro else {"status": "ok", "item": item}
    return {"nome": "confirmar_item", "entrada": {}, "saida": saida, "erro": erro}


def test_entra_antes_da_apresentacao() -> None:
    nomes = [g.__module__.rsplit(".", 1)[-1] for g in ganchos_padrao().depois]
    assert nomes == [
        "preco_pedido",
        "perguntas",
        "aprovacao",
        "troca_presumida",
        "apresentacao",
        "repeticao",
        "retorno",
        "pergunta_final",
        "validacao_saida",
    ]


async def test_item_confirmado_sem_elogio_ganha_o_elogio_no_comeco() -> None:
    texto = await _rodar(DESCREVE, [_confirmar()])
    assert texto == f"Ótima escolha: a bateria em 94% está ótima. {DESCREVE}"


async def test_item_confirmado_pelo_estoque_com_uma_opcao_tambem_conta() -> None:
    estoque = {
        "nome": "consultar_estoque",
        "entrada": {},
        "saida": {"confirmado": True, "sku_confirmado": "IP14-256-ROXO", "opcoes": [ITEM_14]},
        "erro": False,
    }
    texto = await _rodar(DESCREVE, [estoque])
    assert texto.startswith("Ótima escolha: a bateria em 94% está ótima.")


async def test_resposta_que_ja_aprova_nao_muda() -> None:
    texto = "Boa escolha, esse tem bateria ótima! Vai dar um usado na troca?"
    assert await _rodar(texto, [_confirmar()]) == texto


async def test_sem_item_confirmado_nao_muda() -> None:
    assert await _rodar(DESCREVE, []) == DESCREVE
    assert await _rodar(DESCREVE, [_confirmar(erro=True)]) == DESCREVE


async def test_cliente_de_giria_recebe_a_versao_leve() -> None:
    texto = await _rodar(DESCREVE, [_confirmar()], EstadoAtendimento(registro_cliente="giria"))
    assert texto.startswith("Boa escolha! A bateria em 94% está ótima.")


async def test_mensagem_pronta_do_sistema_nao_ganha_elogio() -> None:
    """A ficha e o fechamento sao textos do codigo: o elogio nunca entra neles."""
    ficha = "Confere seu pedido:\n\niPhone 14 seminovo de 256GB.\n\nEstá tudo certo?"
    proposta = {
        "nome": "calcular_proposta",
        "entrada": {},
        "saida": {"bloqueado": False, "mensagem_ao_cliente": ficha},
        "erro": False,
    }
    assert await _rodar(ficha, [_confirmar(), proposta]) == ficha


APRESENTACAO = "Boa tarde. Sou Lucas, especialista em iPhone da Loja Demo Celulares."
ITEM_15PM = {
    "sku": "IP15PM-256-SEMI-AZUL",
    "modelo": "iPhone 15 Pro Max",
    "capacidade": "256GB",
    "cor": "Titânio Azul",
    "condicao": "seminovo",
    "bateria_pct": 89,
}


async def test_elogio_entra_depois_da_abertura() -> None:
    """Eval real de 2026-12-04 (roteiro `formal`): o elogio entrou antes do "Boa tarde"."""
    corpo = (
        "O iPhone 15 Pro Max seminovo de 256 GB, na cor Titânio Azul, está entre as últimas "
        "unidades. Você vai dar um aparelho usado na troca?"
    )
    saida = await aprovacao.processar(
        _ctx(), EstadoAtendimento(), f"{APRESENTACAO} {corpo}", [_confirmar(ITEM_15PM)]
    )
    assert saida.texto == f"{APRESENTACAO} Ótima escolha: os 256GB dão espaço de sobra. {corpo}"


async def test_elogio_entra_depois_da_abertura_com_tudo_certo() -> None:
    """Revisao 1 do PR #208: com "Oi, tudo certo?" (abertura do prompt) o elogio ia na frente."""
    abertura = "Oi, tudo certo? Sou Lucas, especialista da Loja Demo Celulares."
    corpo = (
        "O iPhone 15 Pro Max seminovo está entre as últimas unidades. "
        "Você vai dar um usado na troca?"
    )
    saida = await aprovacao.processar(
        _ctx(), EstadoAtendimento(), f"{abertura} {corpo}", [_confirmar(ITEM_15PM)]
    )
    assert saida.texto == f"{abertura} Ótima escolha: os 256GB dão espaço de sobra. {corpo}"


async def test_elogio_depois_de_boa_tarde_e_tudo_bem() -> None:
    abertura = "Boa tarde! Tudo bem? Sou Lucas, especialista da Loja Demo Celulares."
    corpo = "O iPhone 15 Pro Max seminovo está entre as últimas unidades."
    saida = await aprovacao.processar(
        _ctx(), EstadoAtendimento(), f"{abertura} {corpo}", [_confirmar(ITEM_15PM)]
    )
    assert saida.texto == f"{abertura} Ótima escolha: os 256GB dão espaço de sobra. {corpo}"


async def test_elogio_depois_so_do_cumprimento_quando_a_ia_nao_se_apresentou() -> None:
    texto = await _rodar("Boa tarde! " + DESCREVE, [_confirmar()])
    assert texto == f"Boa tarde! Ótima escolha: a bateria em 94% está ótima. {DESCREVE}"


async def test_ia_ja_elogiou_o_atributo() -> None:
    """Eval real de 2026-12-04: "A cor é muito elegante." ja era o elogio."""
    texto = (
        f"{APRESENTACAO} O iPhone 15 Pro Max seminovo de 256 GB está entre as últimas unidades. "
        "A cor é muito elegante. Você vai dar um aparelho usado na troca?"
    )
    assert await _rodar(texto, [_confirmar(ITEM_15PM)]) == texto


async def test_nao_elogia_a_cor_que_o_cliente_nao_citou() -> None:
    """PRD 010: o elogio da cor entrava mesmo com o cliente sem ter falado de cor."""
    item = {"sku": "IP13-128-AZUL", "modelo": "iPhone 13", "capacidade": "128GB", "cor": "Azul"}
    item["condicao"] = "usado"
    texto = await _rodar(
        "O iPhone 13 está disponível. Vai dar um usado na troca?", [_confirmar(item)]
    )
    assert "cor" not in texto
    assert texto.startswith("Ótima escolha!")


@pytest.mark.parametrize("fala", ["sim", "pode", "ok", "isso", "beleza", "não"])
async def test_afirmativa_ou_negativa_nao_conta_como_citar_a_cor(fala: str) -> None:
    """Revisao do PR #241 (rodada 2): "Quer que eu separe?" -> "sim" elogiava a cor azul que o
    cliente nunca escolheu (PRD 010: nunca escolhemos a cor pelo cliente)."""
    item = {"sku": "IP13-128-AZUL", "modelo": "iPhone 13", "capacidade": "128GB", "cor": "Azul"}
    item["condicao"] = "usado"
    texto = await _rodar_com_fala(
        fala, "O iPhone 13 está disponível. Vai dar um usado na troca?", [_confirmar(item)]
    )
    assert "cor" not in texto


async def test_elogia_a_cor_que_o_cliente_citou() -> None:
    item = {"sku": "IP13-128-AZUL", "modelo": "iPhone 13", "capacidade": "128GB", "cor": "Azul"}
    item["condicao"] = "usado"
    texto = await _rodar_com_fala(
        "quero o azul",
        "O iPhone 13 está disponível. Vai dar um usado na troca?",
        [_confirmar(item)],
    )
    assert "a cor azul é muito bonita" in texto


async def test_tanto_faz_nao_conta_como_citar_a_cor() -> None:
    item = {"sku": "IP13-128-AZUL", "modelo": "iPhone 13", "capacidade": "128GB", "cor": "Azul"}
    item["condicao"] = "usado"
    texto = await _rodar_com_fala(
        "tanto faz a cor",
        "O iPhone 13 está disponível. Vai dar um usado na troca?",
        [_confirmar(item)],
    )
    assert "cor" not in texto
