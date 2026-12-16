"""Gancho `turno/registro` com o perfil de atendimento: uma unica linha de estilo por turno (#196).

O codigo decide o estilo (`domain/estilo`); o gancho so monta a entrada e a nota. Sem perfil, a
nota e a de sempre. Tudo em memoria, sem LLM.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno
from app.application.agente.turno import registro as gancho_registro
from app.application.config.modelos import PerfilLoja
from app.domain.perfil_atendimento import (
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    TomPartida,
    UsoEmoji,
)
from app.domain.registro import Registro, linha_de_registro

_PERFIL = PerfilLoja("nossa loja", "simpático", "", {}, "")


def _voz(
    tom: TomPartida = TomPartida.DESCONTRAIDO,
    emoji: UsoEmoji = UsoEmoji.POUCOS,
    rapport: bool = True,
) -> PerfilAtendimento:
    return PerfilAtendimento(
        respostas=RespostasAtendimento(
            tom=tom,
            emoji=emoji,
            ritmo=Ritmo.DIRETO,
            diferenciais=frozenset(),
            rapport=rapport,
        )
    )


def _ctx(*textos: str, voz: PerfilAtendimento | None = None) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=_PERFIL,
        textos=textos,
        hoje=date(2026, 12, 4),
        agora=datetime(2026, 12, 4, 10, 0, tzinfo=UTC),
        voz=voz,
    )


async def test_sem_perfil_a_nota_e_a_linha_de_registro_de_sempre() -> None:
    estado = replace(
        EstadoAtendimento(), nome_perguntado=True
    )  # a pergunta do nome tem teste a parte
    r = await gancho_registro.processar(_ctx("oi, quero um iphone 13"), estado)
    registro = Registro(r.estado.registro_cliente or "")
    esperado = linha_de_registro(registro, tratamento=None, usa_emoji=False, vocativo=None)
    assert r.notas == (esperado,)


async def test_rapport_ligado_cliente_neutro_vale_a_linha_da_loja() -> None:
    r = await gancho_registro.processar(
        _ctx("oi, quero um iphone 13", voz=_voz()), EstadoAtendimento()
    )
    junto = "\n".join(r.notas)
    assert "Estilo desta resposta (o da loja)" in junto
    assert "descontraído" in junto
    assert "seja cordial e direto, sem gíria. Não use emoji." not in junto
    assert r.estado.tom_resposta == "informal"


async def test_rapport_ligado_cliente_de_giria_e_espelhado() -> None:
    r = await gancho_registro.processar(
        _ctx("salve mano, qnt ta o 16 pro max, parcela no cartão da mina mulher?", voz=_voz()),
        EstadoAtendimento(),
    )
    assert any("gíria" in n and "espelhe" in n for n in r.notas)
    assert r.estado.tom_resposta == "giria"


async def test_rapport_desligado_nao_manda_chamar_de_apelido_e_o_contador_nao_anda() -> None:
    r = await gancho_registro.processar(
        _ctx("fala irmão, tem iphone?", voz=_voz(rapport=False)), EstadoAtendimento()
    )
    junto = "\n".join(r.notas)
    assert r.estado.vocativo_cliente == "irmão"  # o codigo ainda detecta
    assert "chame-o de" not in junto
    assert "irmão" not in junto
    assert "Estilo desta resposta (o da loja)" in junto
    assert r.estado.respostas_com_vocativo == 0
    r2 = await gancho_registro.processar(_ctx("e o 14?", voz=_voz(rapport=False)), r.estado)
    assert r2.estado.respostas_com_vocativo == 0


async def test_rapport_ligado_o_contador_de_vocativo_anda() -> None:
    r = await gancho_registro.processar(
        _ctx("fala irmão, tem iphone?", voz=_voz()), EstadoAtendimento()
    )
    assert r.estado.respostas_com_vocativo == 1


async def test_sem_perfil_o_contador_de_vocativo_anda_como_sempre() -> None:
    r = await gancho_registro.processar(_ctx("fala irmão, tem iphone?"), EstadoAtendimento())
    assert r.estado.respostas_com_vocativo == 1


async def test_rapport_desligado_loja_formal_grava_o_tom_formal_mesmo_com_cliente_de_giria() -> (
    None
):
    r = await gancho_registro.processar(
        _ctx("salve mano, qnt ta o 16 pro max?", voz=_voz(TomPartida.FORMAL, rapport=False)),
        EstadoAtendimento(),
    )
    assert r.estado.registro_cliente == "giria"  # o que o cliente escreveu
    assert r.estado.tom_resposta == "formal"  # o que a resposta usa


async def test_rapport_desligado_mantem_o_tratamento_pedido() -> None:
    estado = replace(EstadoAtendimento(), tratamento="o senhor", registro_cliente="formal")
    r = await gancho_registro.processar(_ctx("Pagarei no Pix.", voz=_voz(rapport=False)), estado)
    assert "o senhor" in "\n".join(r.notas)


async def test_emoji_nenhum_vale_com_rapport_ligado_ou_desligado() -> None:
    for rapport in (True, False):
        r = await gancho_registro.processar(
            _ctx("opa 👍 quanto fica o 15 mano", voz=_voz(emoji=UsoEmoji.NENHUM, rapport=rapport)),
            EstadoAtendimento(),
        )
        assert "Não use emoji" in "\n".join(r.notas)


@pytest.mark.parametrize("rapport", [True, False])
async def test_nome_e_perfil_do_cliente_continuam_nas_notas(rapport: bool) -> None:
    estado = replace(EstadoAtendimento(), nome_cliente="Ricardo")
    r = await gancho_registro.processar(_ctx("oi", voz=_voz(rapport=rapport)), estado)
    assert "Nome do cliente: Ricardo." in r.notas


async def test_sem_perfil_e_sem_tom_detectado_nao_ha_nota_nem_tom_resposta() -> None:
    estado = replace(EstadoAtendimento(), nome_perguntado=True)
    r = await gancho_registro.processar(_ctx(), estado)
    assert r.notas == ()
    assert r.estado.tom_resposta is None


_JEITOS_DO_CLIENTE = (
    "oi, quero um iphone 13",  # neutro
    "Boa tarde, gostaria de saber o preço do iPhone 13.",  # formal
    "salve mano, qnt ta o 16 pro max? 😎",  # giria com emoji
    "eai blz, tem iphone 14 ai? kkk",  # informal
    "Me chamo Ana, prefiro ser chamada de senhora. Tem iphone?",  # tratamento pedido
)


@pytest.mark.parametrize("rapport", [True, False])
@pytest.mark.parametrize("tom", list(TomPartida))
@pytest.mark.parametrize("emoji", list(UsoEmoji))
@pytest.mark.parametrize("texto", _JEITOS_DO_CLIENTE)
async def test_com_perfil_uma_unica_linha_de_tom_e_emoji_por_turno(
    rapport: bool, tom: TomPartida, emoji: UsoEmoji, texto: str
) -> None:
    """Revisao 1 do PR do M19 (2026-12-04): so o caso sem perfil conferia a linha unica. Com
    perfil, em qualquer combinacao, a IA recebe uma so instrucao de tom e emoji no turno."""
    r = await gancho_registro.processar(
        _ctx(texto, voz=_voz(tom, emoji, rapport)), EstadoAtendimento()
    )
    de_estilo = [n for n in r.notas if "emoji" in n.casefold()]
    assert len(de_estilo) == 1, r.notas
    assert not any("Voz da loja" in n for n in r.notas)


async def test_o_gancho_grava_fonte_e_emoji_do_estilo_da_loja() -> None:
    r = await gancho_registro.processar(
        _ctx("oi, quero um iphone 13", voz=_voz(emoji=UsoEmoji.BASTANTE)), EstadoAtendimento()
    )
    assert r.estado.tom_resposta == "informal"
    assert r.estado.fonte_estilo == "loja"
    assert r.estado.emoji_resposta == "livre"


async def test_o_gancho_grava_fonte_cliente_sem_perfil() -> None:
    r = await gancho_registro.processar(_ctx("e aí mano, quero um iphone 13"), EstadoAtendimento())
    assert r.estado.fonte_estilo == "cliente"
    assert r.estado.emoji_resposta == "nunca"


async def test_o_gancho_sem_estilo_limpa_fonte_e_emoji() -> None:
    estado = replace(EstadoAtendimento(), fonte_estilo="loja", emoji_resposta="livre")
    r = await gancho_registro.processar(_ctx(), estado)
    assert r.estado.fonte_estilo is None
    assert r.estado.emoji_resposta is None
