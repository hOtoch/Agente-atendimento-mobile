"""Lista fixa de palavroes: normalizada, por palavra inteira."""

import pytest

from app.domain.palavroes import tem_palavrao


@pytest.mark.parametrize(
    "texto",
    [
        "isso é uma merda",
        "puta que pariu",
        "que porra é essa",
        "CARALHO",
        "vai tomar no cu",
        "seu babaca",
        "vá se foder",
        "filho da puta",
        "que cara otário",
        "arrombado!",
        "que viado",
        "pqp",
        "Caralho, que preço!",
        "desgraça de sistema",  # acento some na normalizacao
        "idiota...",
        "tá uma bosta",
    ],
)
def test_detecta_palavrao(texto: str) -> None:
    assert tem_palavrao(texto) is True


@pytest.mark.parametrize(
    "texto",
    [
        "cuscuz com ovo",
        "custo baixo",
        "computador novo",
        "escudo de proteção",
        "Oi, tudo bem? Show, já separo pra você",
        "rola um desconto",
        "a gente combina",
        "",
        "   ",
        "Bom dia! Aqui é a Loja X",
        "classificação",
    ],
)
def test_nao_recusa_palavra_parecida_nem_texto_limpo(texto: str) -> None:
    assert tem_palavrao(texto) is False


def test_palavra_inteira_cercada_de_pontuacao() -> None:
    assert tem_palavrao("(merda)") is True
    assert tem_palavrao("merdaço") is False
