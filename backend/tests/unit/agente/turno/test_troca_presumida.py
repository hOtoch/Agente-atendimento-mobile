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
        "pergunta_final",
        "validacao_saida",
    ]


async def test_caso_real_ola_tira_a_troca_e_mantem_a_apresentacao_da_ia() -> None:
    texto = await _rodar(CASO_REAL)
    assert "troca" not in texto.lower()
    assert texto == (
        "Olá! Sou da equipe da Loja Demo Celulares. Qual marca e modelo de aparelho você procura?"
    )


async def test_caso_real_com_todos_os_ganchos_nao_fala_de_troca_e_se_apresenta() -> None:
    ctx = _ctx()
    estado = EstadoAtendimento(mensagens_cliente=1)
    texto = CASO_REAL
    for gancho in ganchos_padrao().depois:
        texto = (await gancho(ctx, estado, texto, [])).texto
    assert "troca" not in texto.lower()
    assert "Sou da equipe da Loja Demo Celulares" in texto


@pytest.mark.parametrize(
    "texto",
    [
        "Oi! Vou te ajudar a trocar de aparelho. Qual modelo você quer?",
        "Olá! Aqui é a Ana, e posso cuidar da sua troca. Que aparelho você procura?",
    ],
)
async def test_frases_que_presumem_troca_saem(texto: str) -> None:
    assert "troc" not in (await _rodar(texto)).lower()


async def test_pergunta_sobre_troca_fica() -> None:
    texto = "Ótima escolha! Você vai dar um aparelho na troca ou é compra completa?"
    assert await _rodar(texto, textos=("quero o 15 pro",)) == texto


async def test_cliente_que_citou_a_troca_nao_e_mexido() -> None:
    texto = "Olá! Vou te ajudar com a troca do seu 11. Qual modelo você quer?"
    assert await _rodar(texto, textos=("quero trocar meu iphone 11",)) == texto


async def test_ficha_com_troca_nao_e_mexida() -> None:
    estado = EstadoAtendimento(mensagens_cliente=3)
    estado = replace(estado, ficha=replace(estado.ficha, tem_troca=True))
    texto = "Show! Agora a troca: qual o estado da tela do seu aparelho?"
    afirmacao = "Perfeito, a troca está anotada. Qual a saúde da bateria?"
    assert await _rodar(texto, textos=("ok",), estado=estado) == texto
    assert await _rodar(afirmacao, textos=("ok",), estado=estado) == afirmacao


async def test_nunca_esvazia_a_resposta() -> None:
    texto = "Vou te ajudar com a troca."
    assert await _rodar(texto) == texto


async def test_grava_saida_corrigida_quando_tira_a_troca() -> None:
    saida = await troca_presumida.processar(
        _ctx(), EstadoAtendimento(mensagens_cliente=1), CASO_REAL, []
    )
    assert saida.eventos == (("saida_corrigida", {"tipo": "troca_presumida"}),)


async def test_nao_grava_evento_quando_nada_muda() -> None:
    estado = EstadoAtendimento(mensagens_cliente=1)
    ok = await troca_presumida.processar(_ctx(), estado, "Oi! Qual modelo você quer?", [])
    assert ok.eventos == ()
    # sobra nada: a resposta fica como veio e nao ha correcao a registrar
    sobra = await troca_presumida.processar(_ctx(), estado, "Vou te ajudar com a troca.", [])
    assert sobra.texto == "Vou te ajudar com a troca." and sobra.eventos == ()
