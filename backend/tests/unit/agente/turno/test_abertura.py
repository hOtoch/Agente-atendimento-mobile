"""Gancho `abertura` (spec 056, EQ-435): a primeira resposta da conversa e o texto fixo da abertura.

Sem nome: `resposta_direta` (o LLM nao e chamado) e o estado sai com o nome perguntado. Com o nome
(do perfil do WhatsApp): `mensagem_antes`, enviada antes da resposta do LLM, com a nota para a IA
nao se apresentar de novo. So age quando a IA ainda nao respondeu nada na conversa.

Regra do emoji: a abertura so leva emoji quando a loja usa emoji (perfil com emojis "poucos" ou
"bastante"); "nenhum" ou sem perfil de atendimento (o padrao da Power, sem emoji) = sem emoji.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, ganchos_padrao
from app.application.agente.turno.abertura import EVENTO_ABERTURA, NOTA_JA_SE_APRESENTOU, processar
from app.application.config.modelos import PerfilLoja
from app.domain.abertura import EMOJI_DE_CUMPRIMENTO
from app.domain.perfil_atendimento import (
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    TomPartida,
    UsoEmoji,
)

_PERFIL = PerfilLoja(
    "Conecta Cell",
    "simpático",
    "",
    {},
    "",
    nome_atendente="Bia",
    papel_atendente="consultora de vendas",
)
# 15h em Brasilia (UTC-3) = 18h UTC: o gancho converte para a hora local
_AGORA = datetime(2026, 12, 17, 18, 0, tzinfo=UTC)
_CTX = ContextoTurno(
    loja_id=uuid4(),
    lead_id=uuid4(),
    conversa_id=uuid4(),
    perfil=_PERFIL,
    textos=("quanto ta o iphone 17?",),
    hoje=date(2026, 12, 17),
    agora=_AGORA,
)
_SEM_NOME = "Boa tarde! Meu nome é Bia, consultora de vendas da Conecta Cell. Como posso te chamar?"
_COM_NOME = "Boa tarde, Hugo! Meu nome é Bia, consultora de vendas da Conecta Cell."


def _voz(emoji: UsoEmoji, ritmo: Ritmo = Ritmo.DIRETO) -> PerfilAtendimento:
    return PerfilAtendimento(
        respostas=RespostasAtendimento(
            tom=TomPartida.NEUTRO, emoji=emoji, ritmo=ritmo, diferenciais=frozenset()
        )
    )


def test_e_o_ultimo_gancho_da_cadeia_antes() -> None:
    assert ganchos_padrao().antes[-1] is processar


async def test_sem_nome_a_abertura_e_a_resposta_direta() -> None:
    r = await processar(_CTX, EstadoAtendimento())
    assert r.resposta_direta == _SEM_NOME
    assert r.mensagem_antes is None
    assert r.forcar_handoff is None
    assert r.estado.nome_perguntado is True
    assert r.estado.ultima_resposta_ia == _SEM_NOME
    assert r.eventos == ((EVENTO_ABERTURA, {"com_nome": False}),)


async def test_com_nome_a_abertura_vai_antes_da_resposta_do_llm() -> None:
    estado = EstadoAtendimento(nome_cliente="Hugo")
    r = await processar(_CTX, estado)
    assert r.resposta_direta is None
    assert r.mensagem_antes == _COM_NOME
    assert NOTA_JA_SE_APRESENTOU in r.notas
    assert "não cumprimente nem se apresente de novo" in NOTA_JA_SE_APRESENTOU
    assert r.estado.nome_perguntado is False  # o nome ja e conhecido: nada a perguntar
    assert r.estado.ultima_resposta_ia == _COM_NOME  # a proxima rodada nao abre de novo
    assert r.eventos == ((EVENTO_ABERTURA, {"com_nome": True}),)


@pytest.mark.parametrize("ultima", ["Oi! Qual iPhone você procura?", "x"])
async def test_so_age_na_primeira_resposta(ultima: str) -> None:
    estado = EstadoAtendimento(ultima_resposta_ia=ultima)
    r = await processar(_CTX, estado)
    assert r.resposta_direta is None and r.mensagem_antes is None
    assert r.estado == estado and r.eventos == () and r.notas == ()


async def test_resposta_anterior_em_branco_conta_como_primeira() -> None:
    r = await processar(_CTX, EstadoAtendimento(ultima_resposta_ia="  "))
    assert r.resposta_direta == _SEM_NOME


@pytest.mark.parametrize(
    ("agora_utc", "saudacao"),
    [
        (datetime(2026, 12, 17, 9, 0, tzinfo=UTC), "Bom dia"),  # 6h em Brasilia
        (datetime(2026, 12, 17, 18, 0, tzinfo=UTC), "Boa tarde"),  # 15h
        (datetime(2026, 12, 17, 23, 30, tzinfo=UTC), "Boa noite"),  # 20h30
        (datetime(2026, 12, 18, 1, 0, tzinfo=UTC), "Boa noite"),  # 22h do dia 17 em Brasilia
    ],
)
async def test_saudacao_na_hora_local_da_loja(agora_utc: datetime, saudacao: str) -> None:
    r = await processar(replace(_CTX, agora=agora_utc), EstadoAtendimento())
    assert r.resposta_direta is not None and r.resposta_direta.startswith(f"{saudacao}!")


async def test_hora_sem_fuso_ja_e_local() -> None:
    r = await processar(replace(_CTX, agora=datetime(2026, 12, 17, 8, 0)), EstadoAtendimento())
    assert r.resposta_direta is not None and r.resposta_direta.startswith("Bom dia!")


@pytest.mark.parametrize(
    ("voz", "com_emoji"),
    [
        (None, False),  # sem perfil de atendimento: o padrao da Power nao usa emoji
        (_voz(UsoEmoji.NENHUM), False),
        (_voz(UsoEmoji.POUCOS), True),
        (_voz(UsoEmoji.BASTANTE, Ritmo.CONSULTIVO), True),
    ],
)
async def test_emoji_segue_o_perfil_de_atendimento(
    voz: PerfilAtendimento | None, com_emoji: bool
) -> None:
    r = await processar(replace(_CTX, voz=voz), EstadoAtendimento())
    assert r.resposta_direta is not None
    assert (EMOJI_DE_CUMPRIMENTO in r.resposta_direta) is com_emoji


async def test_sem_atendente_e_sem_papel_apresenta_a_equipe() -> None:
    perfil = replace(_PERFIL, nome_atendente=None, papel_atendente=None)
    r = await processar(replace(_CTX, perfil=perfil), EstadoAtendimento())
    assert r.resposta_direta == "Boa tarde! Aqui é da equipe da Conecta Cell. Como posso te chamar?"


# --- a abertura so na 1a resposta de verdade (EQ-441) -----------------------------------------


async def test_conversa_ja_respondida_nao_abre_mesmo_sem_ultima_resposta_ia() -> None:
    """Conversa com resposta da IA anterior ao campo `ultima_resposta_ia` (2026-12-07), ou so
    atendida pelo vendedor: o turno sabe que ha saida na conversa e o estado nao precisa dizer."""
    ctx = replace(_CTX, conversa_ja_respondida=True)
    r = await processar(ctx, EstadoAtendimento())
    assert r.resposta_direta is None and r.mensagem_antes is None
    assert r.eventos == ()


@pytest.mark.parametrize(
    "marca",
    [{"ia_retornou": True}, {"devolvida_a_ia": True}, {"frase_retorno": "Voltei por aqui."}],
)
async def test_conversa_devolvida_a_ia_nunca_abre(marca: dict[str, object]) -> None:
    """Retorno da IA depois do vendedor: a conversa ja esta no meio, mesmo que nada na tabela de
    mensagens diga isso."""
    r = await processar(_CTX, replace(EstadoAtendimento(), **marca))
    assert r.resposta_direta is None and r.mensagem_antes is None
