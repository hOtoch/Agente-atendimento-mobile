"""`separar_abertura`: cumprimento e apresentacao do comeco do texto (dominio puro).

Caso real (eval real de 2026-12-04, roteiro `formal`): "Boa tarde. Sou Lucas, especialista em
iPhone da Loja Demo Celulares. O iPhone 15 Pro Max ..." — o elogio do codigo entrou antes do
"Boa tarde".
"""

from __future__ import annotations

import pytest

from app.domain.abertura import separar_abertura

NOMES = ("Loja Demo Celulares", "Lucas")
APRESENTACAO = "Boa tarde. Sou Lucas, especialista em iPhone da Loja Demo Celulares."
CORPO = (
    "O *iPhone 15 Pro Max seminovo de 256 GB*, na cor Titânio Azul, está entre as últimas "
    "unidades. Você vai dar um aparelho usado na troca?"
)


def test_cumprimento_e_apresentacao() -> None:
    assert separar_abertura(f"{APRESENTACAO} {CORPO}", NOMES) == (APRESENTACAO, CORPO)


def test_so_o_cumprimento() -> None:
    assert separar_abertura("Boa tarde! O iPhone 15 sai por R$ 4.000,00.") == (
        "Boa tarde!",
        "O iPhone 15 sai por R$ 4.000,00.",
    )


def test_so_a_apresentacao() -> None:
    assert separar_abertura("Aqui é a Ana, da Loja X. Qual modelo você procura?") == (
        "Aqui é a Ana, da Loja X.",
        "Qual modelo você procura?",
    )


def test_quebra_de_linha_entre_as_frases() -> None:
    texto = "Oi!\n\nMe chamo Ana, da Loja X.\n\nQual modelo você procura?"
    assert separar_abertura(texto) == (
        "Oi!\n\nMe chamo Ana, da Loja X.",
        "Qual modelo você procura?",
    )


def test_apresentacao_pelo_nome_da_loja_ou_do_atendente() -> None:
    assert separar_abertura("Lucas na Loja Demo Celulares. Qual modelo?", NOMES) == (
        "Lucas na Loja Demo Celulares.",
        "Qual modelo?",
    )


@pytest.mark.parametrize(
    "texto",
    [
        "O iPhone 15 Pro Max sai por R$ 6.499,00. Para quando você pensa em comprar?",
        "Boa tarde, gostaria de saber se o senhor prefere seminovo ou novo para hoje a tarde.",
        "A Loja Demo Celulares tem o iPhone 15 por R$ 4.000,00 à vista no Pix hoje mesmo.",
        "",
    ],
)
def test_sem_abertura(texto: str) -> None:
    assert separar_abertura(texto, NOMES) == ("", texto)


@pytest.mark.parametrize(
    ("texto", "abertura", "resto"),
    [
        # abertura informal ensinada pelo prompt (`sistema_base.md`): "Oi, <nome>, tudo certo?
        # Sou <atendente>, especialista da <loja>." (revisao 1 do PR #208)
        (
            f"Oi, tudo certo? Sou Lucas, especialista da Loja Demo Celulares. {CORPO}",
            "Oi, tudo certo? Sou Lucas, especialista da Loja Demo Celulares.",
            CORPO,
        ),
        (
            f"Boa tarde! Tudo bem? Sou Lucas, especialista da Loja Demo Celulares. {CORPO}",
            "Boa tarde! Tudo bem? Sou Lucas, especialista da Loja Demo Celulares.",
            CORPO,
        ),
        ("Oi, tudo bem? Qual modelo você procura?", "Oi, tudo bem?", "Qual modelo você procura?"),
        ("Olá, tudo bem com você? Qual modelo?", "Olá, tudo bem com você?", "Qual modelo?"),
    ],
)
def test_pergunta_de_cumprimento_faz_parte_da_abertura(
    texto: str, abertura: str, resto: str
) -> None:
    assert separar_abertura(texto, NOMES) == (abertura, resto)


def test_pergunta_que_nao_e_cumprimento_encerra_a_abertura() -> None:
    texto = "Oi! Qual modelo você procura? Sou Lucas."
    assert separar_abertura(texto, NOMES) == ("Oi!", "Qual modelo você procura? Sou Lucas.")


def test_so_as_frases_do_comeco_contam() -> None:
    texto = "Boa tarde! O iPhone 15 é ótimo. Sou fã dele."
    assert separar_abertura(texto) == ("Boa tarde!", "O iPhone 15 é ótimo. Sou fã dele.")


def test_texto_so_de_abertura_deixa_o_resto_vazio() -> None:
    assert separar_abertura("Boa noite! Sou a Ana.") == ("Boa noite! Sou a Ana.", "")
