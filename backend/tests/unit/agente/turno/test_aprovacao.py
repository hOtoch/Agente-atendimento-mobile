"""Gancho `aprovacao`: item escolhido neste turno sem elogio na resposta ganha um, do codigo.

6a rodada real (2026-12-01): "A única opção disponível é o iPhone 14 seminovo de 256GB, na cor
roxa..." depois de o cliente escolher; o juiz reprovou a aprovacao da escolha.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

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


def _confirmar(item: dict[str, Any] = ITEM_14, *, erro: bool = False) -> dict[str, Any]:
    saida = {"erro": "x"} if erro else {"status": "ok", "item": item}
    return {"nome": "confirmar_item", "entrada": {}, "saida": saida, "erro": erro}


def test_entra_antes_da_apresentacao() -> None:
    nomes = [g.__module__.rsplit(".", 1)[-1] for g in ganchos_padrao().depois]
    assert nomes == ["perguntas", "aprovacao", "troca_presumida", "apresentacao", "validacao_saida"]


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
