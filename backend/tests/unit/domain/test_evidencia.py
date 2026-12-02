"""Evidencia: o cliente disse (ou acabou de ser perguntado) sobre um campo da ficha? (sem IO)

Teste manual do dono (2026-12-01): a IA gravou troca sem o cliente falar nada e perguntou "como o
senhor pretende dar um aparelho na troca, qual é o modelo dele?".
"""

from __future__ import annotations

import pytest

from app.domain.evidencia import Assunto, afirma_troca, assuntos_perguntados, fala_cita

A = Assunto


# --- a fala do cliente cita o assunto ----------------------------------------------------------


@pytest.mark.parametrize(
    ("assunto", "fala"),
    [
        (A.TROCA, "tenho um iphone 12 pra dar na troca"),
        (A.TROCA, "quero dar meu usado"),
        (A.DATA, "compro hoje"),
        (A.DATA, "compro hj"),
        (A.DATA, "semana que vem"),
        (A.DATA, "dia 15"),
        (A.DATA, "no sábado"),
        (A.DATA, "só mês que vem, quando cair o salário"),
        (A.PAGAMENTO, "pago no pix"),
        (A.PAGAMENTO, "à vista"),
        (A.PAGAMENTO, "no cartão de crédito"),
        (A.PAGAMENTO, "em 12x"),
        (A.PARCELAS, "em 10 vezes"),
        (A.PARCELAS, "12x"),
        (A.BANDEIRA, "é visa"),
        (A.BANDEIRA, "mastercard"),
        (A.ENTRADA, "dou 1000 de entrada"),
    ],
)
def test_fala_cita_o_assunto(assunto: Assunto, fala: str) -> None:
    assert fala_cita(assunto, fala)


@pytest.mark.parametrize(
    ("assunto", "fala"),
    [
        (A.TROCA, "quero o cinza"),
        (A.TROCA, "quero o iphone 15 pro max"),
        (A.DATA, "quero o cinza"),
        (A.PAGAMENTO, "quero o cinza"),
        (A.PAGAMENTO, "quanto custa o 15 pro max?"),
        (A.PARCELAS, "quero o 256"),
        (A.BANDEIRA, "pago no cartão"),
        (A.ENTRADA, "pago no pix"),
    ],
)
def test_fala_nao_cita_o_assunto(assunto: Assunto, fala: str) -> None:
    assert not fala_cita(assunto, fala)


# --- o que a IA perguntou na ultima resposta ----------------------------------------------------


def test_assuntos_perguntados_olham_so_as_frases_com_interrogacao() -> None:
    texto = "Anotei que você não tem troca. Para quando você pretende comprar?"
    assert assuntos_perguntados(texto) == frozenset({A.DATA})


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("Você vai dar um aparelho usado na troca?", {A.TROCA}),
        ("Como você prefere pagar: Pix, débito, crédito ou entrada mais cartão?", {A.PAGAMENTO}),
        ("Em quantas vezes você quer parcelar?", {A.PARCELAS}),
        ("Qual a bandeira do cartão?", {A.BANDEIRA}),
        ("Qual o valor da entrada?", {A.ENTRADA}),
        ("Qual cor você prefere?", set()),
        ("", set()),
    ],
)
def test_assuntos_perguntados(texto: str, esperado: set[Assunto]) -> None:
    assert assuntos_perguntados(texto) == frozenset(esperado)


# --- "tem troca" so com fala afirmativa --------------------------------------------------------


@pytest.mark.parametrize(
    ("fala", "perguntou", "esperado"),
    [
        ("tenho um 13 pra troca", False, True),  # citou a troca
        ("tenho um iphone 12", False, True),  # contou o aparelho que tem
        ("quero o cinza", False, False),  # o caso do teste manual
        ("sim", True, True),  # respondeu a pergunta da troca
        ("tenho sim, um 12", True, True),
        ("um iphone 11 de 128", True, True),  # respondeu com o aparelho
        ("quero o cinza", True, False),  # a IA perguntou, mas ele falou de outra coisa
        ("não tenho", True, False),
    ],
)
def test_afirma_troca(fala: str, perguntou: bool, esperado: bool) -> None:
    assert afirma_troca(fala, perguntou=perguntou) is esperado
