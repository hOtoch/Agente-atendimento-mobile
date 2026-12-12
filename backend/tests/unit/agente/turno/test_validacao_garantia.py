"""Gancho `validacao_saida`: garantia dita pela IA diferente da cadastrada (spec 029, T5).

Caso reportado pelo dono (2026-12-11): a IA disse "1 ano de garantia" para um seminovo cuja
garantia cadastrada e de 90 dias.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, SaidaProcessada, validacao_saida
from app.application.config.modelos import PerfilLoja

SEM_CADASTRO = "O vendedor confirma a garantia certinho pra você."


def _ctx(
    garantia: str | None = None,
    novo: str | None = None,
    seminovo: str | None = None,
) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja(
            nome_exibicao="Loja",
            tom_de_voz="",
            endereco="Rua A, 1",
            horarios={},
            whatsapp_contato="5511999990000",
            garantia=garantia,
            garantia_novo=novo,
            garantia_seminovo=seminovo,
        ),
        textos=("e a garantia?",),
        hoje=date(2026, 12, 11),
        agora=datetime(2026, 12, 11, 15, 0, tzinfo=UTC),
    )


async def _rodar(ctx: ContextoTurno, texto: str) -> SaidaProcessada:
    return await validacao_saida.processar(ctx, EstadoAtendimento(), texto, ())


async def test_garantia_divergente_e_trocada_pela_cadastrada() -> None:
    saida = await _rodar(
        _ctx(seminovo="90 dias", novo="6 meses"),
        "Esse aparelho tem 1 ano de garantia.",
    )
    assert saida.texto == "Garantia do novo: 6 meses. Garantia do seminovo: 90 dias."
    assert saida.eventos == (("saida_corrigida", {"tipo": "garantia_divergente"}),)


async def test_garantia_certa_fica() -> None:
    texto = "A garantia é de 90 dias."
    saida = await _rodar(_ctx(garantia="90 dias"), texto)
    assert saida.texto == texto
    assert saida.eventos == ()


async def test_frase_sem_garantia_fica() -> None:
    texto = "A bateria dura 1 dia."
    saida = await _rodar(_ctx(garantia="90 dias"), texto)
    assert saida.texto == texto
    assert saida.eventos == ()


async def test_so_a_frase_divergente_e_trocada() -> None:
    saida = await _rodar(
        _ctx(garantia="90 dias"),
        "Achei o iPhone 15 azul. Ele tem 1 ano de garantia. Quer fechar?",
    )
    assert saida.texto == "Achei o iPhone 15 azul. Garantia: 90 dias. Quer fechar?"


async def test_sem_cadastro_troca_pela_frase_do_vendedor() -> None:
    saida = await _rodar(_ctx(), "Tem 6 meses de garantia, tá?")
    assert saida.texto == SEM_CADASTRO
    assert saida.eventos == (("saida_corrigida", {"tipo": "garantia_divergente"}),)


async def test_duas_frases_divergentes_viram_uma_so() -> None:
    saida = await _rodar(
        _ctx(garantia="90 dias"), "Tem 1 ano de garantia. A garantia é de 12 meses."
    )
    assert saida.texto == "Garantia: 90 dias."
