"""Perguntas de uma resposta da IA (spec 037, item 10).

Caso real de 2026-12-14 (PRD 037): a IA mandou duas perguntas na mesma mensagem ("para quando
voce pensa em comprar" e "qual opcao prefere, novo ou seminovo?"). O codigo so garantia pelo menos
uma (`pergunta_final`); aqui se conta quantas perguntas de verdade a resposta tem.
"""

from __future__ import annotations

import pytest

from app.domain.perguntas_resposta import mais_de_uma_pergunta, perguntas_da_resposta


def test_uma_pergunta() -> None:
    assert perguntas_da_resposta("Qual cor você prefere?") == ["Qual cor você prefere?"]


def test_duas_perguntas_na_mesma_linha() -> None:
    texto = "Qual cor você prefere? E pra quando seria a compra?"
    assert perguntas_da_resposta(texto) == [
        "Qual cor você prefere?",
        "E pra quando seria a compra?",
    ]
    assert mais_de_uma_pergunta(texto)


def test_duas_perguntas_em_linhas_diferentes() -> None:
    texto = "Para quando você pensa em comprar?\n\nQual opção prefere, novo ou seminovo?"
    assert len(perguntas_da_resposta(texto)) == 2
    assert mais_de_uma_pergunta(texto)


def test_pergunta_seguida_de_afirmacao_nao_conta_a_afirmacao() -> None:
    texto = "Qual a bateria do aparelho? Você confere em Ajustes > Bateria."
    assert perguntas_da_resposta(texto) == ["Qual a bateria do aparelho?"]
    assert not mais_de_uma_pergunta(texto)


def test_afirmacao_antes_da_pergunta() -> None:
    texto = "O iPhone 16 de 256GB custa R$ 4.400,00 à vista. Quer ver outra cor?"
    assert perguntas_da_resposta(texto) == ["Quer ver outra cor?"]


def test_interrogacao_de_url_nao_conta() -> None:
    texto = "Veja em https://loja.com/produto?id=3 e me diga: qual cor você prefere?"
    assert perguntas_da_resposta(texto) == [texto]
    assert not mais_de_uma_pergunta(texto)


def test_url_sozinha_nao_e_pergunta() -> None:
    assert perguntas_da_resposta("Veja https://loja.com/produto?id=3 ok.") == []


def test_url_e_uma_pergunta_de_verdade_sao_uma_so() -> None:
    texto = "Olha https://loja.com/p?id=3 e https://loja.com/q?id=4. Qual você quer?"
    assert len(perguntas_da_resposta(texto)) == 1


def test_emoji_depois_da_pergunta_nao_vira_outra_frase() -> None:
    assert len(perguntas_da_resposta("Qual cor você prefere? 😊")) == 1


def test_pergunta_entre_aspas_ou_parenteses() -> None:
    assert len(perguntas_da_resposta('Ficou na dúvida ("qual cor?") ou já escolheu?')) == 1


def test_interrogacoes_repetidas_contam_uma() -> None:
    assert len(perguntas_da_resposta("Sério??")) == 1


@pytest.mark.parametrize("texto", ["", "   ", "Oi, tudo bem.", "Fechado!"])
def test_sem_pergunta(texto: str) -> None:
    assert perguntas_da_resposta(texto) == []
    assert not mais_de_uma_pergunta(texto)


def test_cumprimento_nao_conta_como_pergunta_a_mais() -> None:
    texto = "Oi, tudo bem? Qual aparelho você procura?"
    assert len(perguntas_da_resposta(texto)) == 2
    assert not mais_de_uma_pergunta(texto)
    assert mais_de_uma_pergunta("Tudo bem? Qual cor você prefere? E pra quando seria a compra?")


def test_emendadas_com_e() -> None:
    """Caso real de 2026-12-17: duas perguntas ligadas por "e" na mesma frase, com um so "?"."""
    texto = (
        "Boa noite! Não temos o iPhone 18 Pro Max, mas posso te mostrar o 17 Pro. "
        "Como posso te chamar e quer conferir esse modelo?"
    )
    assert len(perguntas_da_resposta(texto)) == 2
    assert mais_de_uma_pergunta(texto)
    assert mais_de_uma_pergunta("Como posso te chamar e quer conferir esse modelo?")


def test_emendadas_tres_com_e_contam_tres() -> None:
    assert len(perguntas_da_resposta("Qual a cor e qual a capacidade e quando quer comprar?")) == 3


@pytest.mark.parametrize(
    "texto",
    [
        "Novo ou seminovo?",
        "Qual cor e capacidade você prefere?",
        "Qual a cor e a capacidade que você quer?",
        "Não temos o 18, mas posso te mostrar o 17 Pro e quer conferir?",
        "Prefere pagar à vista ou quer que eu faça uma simulação?",
        "Quer ver o preto e o azul?",
        "O que você vai usar mais e como?",
        "Você usa para fotos e jogos?",
    ],
)
def test_uma_pergunta_so_nao_e_dividida(texto: str) -> None:
    assert len(perguntas_da_resposta(texto)) == 1
    assert not mais_de_uma_pergunta(texto)


def test_e_depois_do_cumprimento_nao_soma() -> None:
    assert not mais_de_uma_pergunta("Tudo bem e você?")
