"""`pede_atendente` e `avisa_transferencia`: regras puras sobre o texto."""

from __future__ import annotations

import pytest

from app.domain.pedido_atendente import avisa_transferencia, pede_atendente

PEDIDOS = [
    "quero falar com atendente",
    "Quero falar com um atendente, por favor",
    "prefiro falar com uma pessoa",
    "Prefiro falar com uma PESSOA mesmo",
    "tem alguém aí?",
    "Tem alguem ai",
    "oi, tem alguém por aí?",
    "humano",
    "Quero um humano",
    "atendente humano por favor",
    "me passa para um atendente",
    "me passa pro vendedor",
    "chama um vendedor",
    "chame o gerente",
    "pode me transferir para um atendente?",
    "preciso falar com o gerente",
    "quero falar com o vendedor",
    "queria falar com alguém da loja",
    "quero uma pessoa de verdade",
    "me atende uma pessoa real",
    "atendente",
    "ninguém me atende aqui",
    "preciso de um atendente",
    "gostaria de falar com um responsável",
]

NAO_PEDEM = [
    "sou pessoa jurídica",
    "preciso de nota para pessoa física",
    "posso comprar como pessoa jurídica?",
    "o atendente foi super atencioso, obrigado",
    "obrigado pelo atendimento",
    "vou falar com minha esposa antes de decidir",
    "preciso falar com meu marido",
    "quero um iphone 15 de 128",
    "qual o valor do 16 pro?",
    "uma pessoa vai retirar o aparelho pra mim",
    "meu amigo é vendedor de carros",
    "",
    "   ",
    "tem desconto no pix?",
    "o vendedor me indicou vocês",
    "sou o gerente da loja do lado",
    "alguém me indicou a loja de vocês",
    "tem alguma cor disponível?",
]


@pytest.mark.parametrize("texto", PEDIDOS)
def test_pedidos_de_pessoa(texto: str) -> None:
    assert pede_atendente(texto) is True


@pytest.mark.parametrize("texto", NAO_PEDEM)
def test_nao_e_pedido_de_pessoa(texto: str) -> None:
    assert pede_atendente(texto) is False


AVISOS = [
    "Vou chamar um vendedor da loja para continuar com você.",
    "Só um instante, vou chamar um especialista para te ajudar 🙂",
    "Já avisei nossa equipe, em instantes alguém te responde.",
    "Um ATENDENTE vai continuar por aqui.",
    "Combinado! Um vendedor vai continuar o atendimento com você na loja.",
]

NAO_AVISAM = [
    "O iPhone 15 128 GB custa R$ 4.299.",
    "Qual a cor que você prefere?",
    "Pode me mandar de novo, por favor?",
    "",
]


@pytest.mark.parametrize("texto", AVISOS)
def test_texto_que_avisa_da_transferencia(texto: str) -> None:
    assert avisa_transferencia(texto) is True


@pytest.mark.parametrize("texto", NAO_AVISAM)
def test_texto_que_nao_avisa_da_transferencia(texto: str) -> None:
    assert avisa_transferencia(texto) is False
