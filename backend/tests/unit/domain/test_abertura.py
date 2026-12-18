"""Abertura fixa da conversa (spec 056, PRD "Abertura fixa"): texto escrito pelo codigo.

Caso real que motivou a spec (2026-12-16): cada conversa comecava de um jeito, porque a
apresentacao e a pergunta do nome passavam pela IA. A funcao e pura: mesmos dados, mesmo texto.
"""

from __future__ import annotations

import pytest

from app.domain.abertura import (
    EMOJI_DE_CUMPRIMENTO,
    e_pergunta_de_cumprimento,
    pedido_alem_do_cumprimento,
    texto_da_abertura,
)

LOJA = "Conecta Cell"
PAPEL = "consultora de vendas"


def _abertura(**mudancas: object) -> str:
    dados: dict[str, object] = {
        "saudacao": "boa tarde",
        "loja": LOJA,
        "atendente": "Bia",
        "papel": PAPEL,
        "nome_cliente": None,
        "com_emoji": False,
    }
    dados.update(mudancas)
    return texto_da_abertura(**dados)  # type: ignore[arg-type]


def test_sem_nome_termina_perguntando_o_nome() -> None:
    assert _abertura() == (
        "Boa tarde! Meu nome é Bia, consultora de vendas da Conecta Cell. Como posso te chamar?"
    )


def test_com_nome_chama_pelo_nome_e_nao_pergunta() -> None:
    assert _abertura(saudacao="bom dia", nome_cliente="Hugo") == (
        "Bom dia, Hugo! Meu nome é Bia, consultora de vendas da Conecta Cell."
    )


def test_sem_atendente_e_sem_papel_e_da_equipe_da_loja() -> None:
    assert _abertura(atendente=None, papel=None) == (
        "Boa tarde! Aqui é da equipe da Conecta Cell. Como posso te chamar?"
    )


@pytest.mark.parametrize("vazio", ["", "   ", None])
def test_atendente_vazio_vale_como_sem_atendente(vazio: str | None) -> None:
    assert _abertura(atendente=vazio, papel=vazio) == (
        "Boa tarde! Aqui é da equipe da Conecta Cell. Como posso te chamar?"
    )


def test_sem_atendente_ignora_o_papel() -> None:
    # "Aqui é consultora de vendas" nao soa bem e o codigo nao adivinha o genero.
    assert _abertura(atendente=None) == (
        "Boa tarde! Aqui é da equipe da Conecta Cell. Como posso te chamar?"
    )


def test_atendente_sem_papel_e_da_equipe_da_loja() -> None:
    assert _abertura(papel=None) == (
        "Boa tarde! Meu nome é Bia, da equipe da Conecta Cell. Como posso te chamar?"
    )


def test_papel_que_ja_cita_a_loja_nao_repete_a_loja() -> None:
    assert _abertura(papel="consultora de vendas da Conecta Cell") == (
        "Boa tarde! Meu nome é Bia, consultora de vendas da Conecta Cell. Como posso te chamar?"
    )
    assert _abertura(papel="consultora da CONECTA CELL") == (
        "Boa tarde! Meu nome é Bia, consultora da CONECTA CELL. Como posso te chamar?"
    )


def test_nunca_poe_artigo_antes_do_nome_da_atendente() -> None:
    assert " a Bia" not in _abertura()
    assert "Meu nome é Bia," in _abertura()


@pytest.mark.parametrize(
    ("saudacao", "esperado"),
    [("bom dia", "Bom dia!"), ("boa tarde", "Boa tarde!"), ("boa noite", "Boa noite!")],
)
def test_saudacao_da_hora(saudacao: str, esperado: str) -> None:
    assert _abertura(saudacao=saudacao).startswith(esperado)


def test_com_emoji_entra_um_emoji_fixo_no_fim_da_apresentacao_antes_da_pergunta() -> None:
    texto = _abertura(com_emoji=True)
    assert texto == (
        f"Boa tarde! Meu nome é Bia, consultora de vendas da Conecta Cell. "
        f"{EMOJI_DE_CUMPRIMENTO} Como posso te chamar?"
    )
    assert texto.count(EMOJI_DE_CUMPRIMENTO) == 1


def test_com_emoji_e_nome_o_emoji_fecha_o_texto() -> None:
    assert _abertura(com_emoji=True, nome_cliente="Hugo") == (
        f"Boa tarde, Hugo! Meu nome é Bia, consultora de vendas da Conecta Cell. "
        f"{EMOJI_DE_CUMPRIMENTO}"
    )


def test_sem_emoji_o_texto_nao_tem_emoji() -> None:
    assert EMOJI_DE_CUMPRIMENTO not in _abertura(com_emoji=False)


def test_nome_do_cliente_so_com_espacos_vale_como_sem_nome() -> None:
    assert _abertura(nome_cliente="  ").endswith("Como posso te chamar?")


@pytest.mark.parametrize(
    "frase",
    ["Tudo bem?", "Oi, tudo certo?", "Olá, tudo bem com você?", "Como vai?"],
)
def test_pergunta_de_cumprimento(frase: str) -> None:
    assert e_pergunta_de_cumprimento(frase)


@pytest.mark.parametrize(
    "frase",
    ["Qual modelo você procura?", "Você vai dar um aparelho na troca?", "Boa tarde!"],
)
def test_pergunta_que_nao_e_de_cumprimento(frase: str) -> None:
    assert not e_pergunta_de_cumprimento(frase)


# --- o pedido que veio junto com o cumprimento (EQ-435) ---------------------------------------


def test_pedido_alem_do_cumprimento_guarda_o_que_o_cliente_escreveu() -> None:
    assert pedido_alem_do_cumprimento(("boa noite, quanto ta o iphone 17 pro max?",)) == (
        "boa noite, quanto ta o iphone 17 pro max?"
    )


def test_pedido_alem_do_cumprimento_junta_as_mensagens_do_turno() -> None:
    assert pedido_alem_do_cumprimento(("oi", "tem iphone 16?")) == "oi tem iphone 16?"


@pytest.mark.parametrize(
    "textos",
    [("oi",), ("Boa tarde!",), ("oii, tudo bem?",), ("bom dia, tudo bom?",), ("e aí",), ("",), ()],
)
def test_so_cumprimento_nao_e_pedido(textos: tuple[str, ...]) -> None:
    assert pedido_alem_do_cumprimento(textos) is None


def test_pedido_muito_longo_e_cortado() -> None:
    longo = "quero um iphone " + "muito " * 200
    achado = pedido_alem_do_cumprimento((longo,))
    assert achado is not None and len(achado) <= 300
