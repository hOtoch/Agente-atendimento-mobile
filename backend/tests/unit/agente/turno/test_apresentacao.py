"""Gancho `apresentacao`: a 1a resposta da IA na conversa sempre traz quem esta falando (#111)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, apresentacao, ganchos_padrao
from app.application.config.modelos import PerfilLoja


def _perfil(**kw: Any) -> PerfilLoja:
    base: dict[str, Any] = {
        "nome_exibicao": "Loja Demo",
        "tom_de_voz": "",
        "endereco": "Rua A, 1",
        "horarios": {},
        "whatsapp_contato": "",
    }
    base.update(kw)
    return PerfilLoja(**base)


def _ctx(perfil: PerfilLoja | None = None, textos: tuple[str, ...] = ("oi",)) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=perfil or _perfil(),
        textos=textos,
        hoje=date(2026, 12, 1),
        agora=datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
    )


def _primeira(n: int = 1) -> EstadoAtendimento:
    return EstadoAtendimento(mensagens_cliente=n)


async def _rodar(
    texto: str,
    *,
    perfil: PerfilLoja | None = None,
    estado: EstadoAtendimento | None = None,
    textos: tuple[str, ...] = ("oi",),
) -> str:
    saida = await apresentacao.processar(_ctx(perfil, textos), estado or _primeira(), texto, [])
    return saida.texto


def test_entra_na_ordem_depois_das_perguntas_e_antes_da_validacao() -> None:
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


async def test_primeira_resposta_sem_apresentacao_ganha_a_frase_com_nome_e_papel() -> None:
    perfil = _perfil(nome_atendente="Ana", papel_atendente="especialista")
    texto = await _rodar("O iPhone 15 Pro Max sai por *R$ 7.000,00*. Para quando?", perfil=perfil)
    assert texto == (
        "Aqui é Ana, especialista da Loja Demo. O iPhone 15 Pro Max sai por *R$ 7.000,00*. "
        "Para quando?"
    )


async def test_com_nome_e_sem_papel_diz_da_equipe() -> None:
    perfil = _perfil(nome_atendente="Ana")
    texto = await _rodar("Temos sim! Qual capacidade?", perfil=perfil)
    assert texto.startswith("Aqui é Ana, da equipe da Loja Demo. Temos sim!")


async def test_sem_nome_diz_da_equipe_da_loja() -> None:
    texto = await _rodar("Temos sim! Qual capacidade?")
    assert texto == "Aqui é da equipe da Loja Demo. Temos sim! Qual capacidade?"


@pytest.mark.parametrize("registro", ["informal", "giria"])
async def test_cliente_informal_ou_de_giria_ganha_frase_curta_e_leve(registro: str) -> None:
    estado = EstadoAtendimento(mensagens_cliente=1, registro_cliente=registro)
    texto = await _rodar("Temos sim! Qual capacidade?", estado=estado)
    assert texto == "Aqui é da Loja Demo! Temos sim! Qual capacidade?"


async def test_cliente_informal_com_nome_do_atendente() -> None:
    perfil = _perfil(nome_atendente="Ana", papel_atendente="especialista em iPhone")
    estado = EstadoAtendimento(mensagens_cliente=1, registro_cliente="giria")
    texto = await _rodar("Temos sim! Qual capacidade?", perfil=perfil, estado=estado)
    assert texto == "Aqui é Ana da Loja Demo! Temos sim! Qual capacidade?"


@pytest.mark.parametrize("registro", ["formal", "neutro", None])
async def test_cliente_formal_ou_neutro_mantem_a_frase_de_sempre(registro: str | None) -> None:
    perfil = _perfil(nome_atendente="Ana", papel_atendente="especialista em iPhone")
    estado = EstadoAtendimento(mensagens_cliente=1, registro_cliente=registro)
    texto = await _rodar("Temos sim!", perfil=perfil, estado=estado)
    assert texto == "Aqui é Ana, especialista em iPhone da Loja Demo. Temos sim!"


async def test_a_frase_entra_depois_da_saudacao_de_abertura() -> None:
    perfil = _perfil(nome_atendente="Ana", papel_atendente="especialista")
    texto = await _rodar(
        "Boa tarde! O iPhone 15 sai por *R$ 4.000,00*. Para quando?", perfil=perfil
    )
    assert texto == (
        "Boa tarde! Aqui é Ana, especialista da Loja Demo. O iPhone 15 sai por *R$ 4.000,00*. "
        "Para quando?"
    )


@pytest.mark.parametrize(
    "texto",
    [
        "Oi! Sou a Ana, da Loja Demo. Qual aparelho você procura?",
        "Olá, eu me chamo Ana. Qual aparelho você procura?",
        "Oi! Aqui é a Ana. Qual aparelho você procura?",
        "Boa tarde! Você fala com a equipe da Loja Demo. Qual aparelho?",
        "Oi! Seja bem-vindo à Loja Demo. Qual aparelho você procura?",
        "Fala! Ana aqui, tudo certo? Qual celular?",
    ],
)
async def test_resposta_que_ja_se_apresenta_nao_muda(texto: str) -> None:
    perfil = _perfil(nome_atendente="Ana")
    assert await _rodar(texto, perfil=perfil) == texto


async def test_so_a_primeira_resposta_da_conversa_ganha_a_frase() -> None:
    texto = "Temos sim! Qual capacidade?"
    assert await _rodar(texto, estado=_primeira(3)) == texto  # 3 mensagens, 1 neste turno
    assert await _rodar(texto, estado=EstadoAtendimento()) == texto  # nada contado: nao mexe


async def test_turno_com_varias_mensagens_ainda_e_a_primeira() -> None:
    texto = await _rodar(
        "Temos sim! Qual capacidade?", estado=_primeira(2), textos=("oi", "tem iphone 15?")
    )
    assert texto.startswith("Aqui é da equipe da Loja Demo.")


async def test_texto_vazio_nao_ganha_a_frase() -> None:
    assert await _rodar("   ") == "   "
