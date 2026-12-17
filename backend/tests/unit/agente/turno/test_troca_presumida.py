"""Gancho `troca_presumida`: a IA nao presume uma troca que o cliente nao mencionou.

Caso real (producao, 2026-12-02): o cliente mandou so "ola" e a IA respondeu "Olá! Sou da equipe da
Loja Demo Celulares e vou ajudar você com a troca. Qual marca e modelo de aparelho você procura?".
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, ganchos_padrao, troca_presumida
from app.application.config.modelos import PerfilLoja

CASO_REAL = (
    "Olá! Sou da equipe da Loja Demo Celulares e vou ajudar você com a troca. "
    "Qual marca e modelo de aparelho você procura?"
)


def _perfil(**kw: Any) -> PerfilLoja:
    base: dict[str, Any] = {
        "nome_exibicao": "Loja Demo Celulares",
        "tom_de_voz": "",
        "endereco": "Rua A, 1",
        "horarios": {},
        "whatsapp_contato": "",
    }
    base.update(kw)
    return PerfilLoja(**base)


def _ctx(textos: tuple[str, ...] = ("ola",), perfil: PerfilLoja | None = None) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=perfil or _perfil(),
        textos=textos,
        hoje=date(2026, 12, 2),
        agora=datetime(2026, 12, 2, 21, 20, tzinfo=UTC),
    )


async def _rodar(
    texto: str,
    *,
    textos: tuple[str, ...] = ("ola",),
    estado: EstadoAtendimento | None = None,
) -> str:
    est = estado or EstadoAtendimento(mensagens_cliente=1)
    return (await troca_presumida.processar(_ctx(textos), est, texto, [])).texto


def test_ordem_dos_ganchos_de_saida() -> None:
    nomes = [g.__module__.rsplit(".", 1)[-1] for g in ganchos_padrao().depois]
    assert nomes == [
        "falha_consulta",
        "preco_pedido",
        "ameaca",
        "cor_mais_barata",
        "troca_presumida",
        "repeticao",
        "retorno",
        "validacao_saida",
    ]


async def _falta(
    texto: str,
    *,
    textos: tuple[str, ...] = ("ola",),
    estado: EstadoAtendimento | None = None,
) -> str | None:
    est = estado or EstadoAtendimento(mensagens_cliente=1)
    return await troca_presumida.falta(_ctx(textos), est, texto, [])


async def test_caso_real_ola_pede_a_reescrita_sem_ditar_a_frase() -> None:
    """Spec 054: o verificador pede a reescrita; o texto da IA nao e cortado pelo codigo."""
    nota = await _falta(CASO_REAL)
    assert nota is not None
    assert "ainda não falou de troca" in nota
    assert "não afirme nada sobre troca" in nota
    assert CASO_REAL not in nota and "Qual marca" not in nota


async def test_vou_te_ajudar_com_a_troca_sem_troca_na_conversa_pede_reescrita() -> None:
    assert await _falta("Oi! Vou te ajudar com a troca. Qual modelo você quer?") is not None


async def test_processar_nao_corta_mais_e_nao_grava_evento() -> None:
    saida = await troca_presumida.processar(
        _ctx(), EstadoAtendimento(mensagens_cliente=1), CASO_REAL, []
    )
    assert saida.texto == CASO_REAL
    assert saida.eventos == ()


@pytest.mark.parametrize(
    "texto",
    [
        "Oi! Vou te ajudar a trocar de aparelho. Qual modelo você quer?",
        "Olá! Aqui é a Ana, e posso cuidar da sua troca. Que aparelho você procura?",
        "Vou te ajudar com a troca.",
    ],
)
async def test_frases_que_presumem_troca_pedem_reescrita(texto: str) -> None:
    assert await _falta(texto) is not None
    saida = await troca_presumida.processar(
        _ctx(), EstadoAtendimento(mensagens_cliente=1), texto, []
    )
    assert saida.texto == texto


async def test_pergunta_sobre_troca_nao_pede_reescrita() -> None:
    texto = "Ótima escolha! Você vai dar um aparelho na troca ou é compra completa?"
    assert await _falta(texto, textos=("quero o 15 pro",)) is None


async def test_texto_sem_troca_nao_pede_reescrita() -> None:
    assert await _falta("Oi! Qual modelo você quer?") is None
    assert await _falta("   ") is None


async def test_cliente_que_citou_a_troca_nao_pede_reescrita() -> None:
    texto = "Olá! Vou te ajudar com a troca do seu 11. Qual modelo você quer?"
    assert await _falta(texto, textos=("quero trocar meu iphone 11",)) is None


async def test_ficha_com_troca_nao_pede_reescrita() -> None:
    estado = EstadoAtendimento(mensagens_cliente=3)
    estado = replace(estado, ficha=replace(estado.ficha, tem_troca=True))
    texto = "Show! Agora a troca: qual o estado da tela do seu aparelho?"
    afirmacao = "Perfeito, a troca está anotada. Qual a saúde da bateria?"
    assert await _falta(texto, textos=("ok",), estado=estado) is None
    assert await _falta(afirmacao, textos=("ok",), estado=estado) is None


async def test_troca_ja_perguntada_nao_pede_reescrita() -> None:
    estado = replace(EstadoAtendimento(mensagens_cliente=3), troca_perguntada=True)
    assert await _falta("Perfeito, vou cuidar da troca.", textos=("ok",), estado=estado) is None
