"""Limpeza deterministica do texto que o modelo devolve antes de ir ao cliente."""

from __future__ import annotations

import pytest

from app.application.agente.texto_resposta import sem_repeticao, validar_saida

FRASE = "Você não vai dar aparelho usado na troca. Quando pretende fazer a compra?"


@pytest.mark.parametrize(
    "texto",
    [
        f"{FRASE}\n{FRASE}",
        f"{FRASE}\n\n{FRASE}",
        f"{FRASE} {FRASE}",
        f"{FRASE}\n{FRASE}\n{FRASE}",
    ],
)
def test_texto_repetido_pelo_modelo_sai_uma_vez_so(texto: str) -> None:
    assert sem_repeticao(texto) == FRASE


def test_linha_repetida_em_sequencia_some_e_o_resto_fica() -> None:
    texto = "Temos duas opções:\n- iPhone 15 novo\n- iPhone 15 novo\n- iPhone 15 seminovo"
    assert sem_repeticao(texto) == "Temos duas opções:\n- iPhone 15 novo\n- iPhone 15 seminovo"


def test_texto_sem_repeticao_nao_muda() -> None:
    texto = "Oi! Qual modelo você procura?\n\nTemos iPhone e Samsung."
    assert sem_repeticao(texto) == texto


def test_linha_igual_mas_nao_seguida_fica() -> None:
    texto = "Pix\nCartão\nPix"
    assert sem_repeticao(texto) == texto


# --- a ordem da pergunta e da IA (spec 016, #307) ---------------------------------------------


def test_validar_saida_nao_move_a_pergunta_caso_2026_12_07() -> None:
    """Caso de 2026-12-07 (loja demo): a IA mandou "Anotei que a carcaca tem marcas. Qual e a
    saude da bateria? Voce pode conferir em Ajustes > Bateria > Saude da Bateria." e o codigo
    (`pergunta_no_fim`) levava a pergunta para o fim, deixando a dica de onde conferir antes dela.
    Decisao do dono (2026-12-08): o codigo nunca mexe na ordem; a pergunta fica onde a IA a pos.
    """
    texto = (
        "Anotei que a carcaça tem marcas. Qual é a saúde da bateria? "
        "Você pode conferir em Ajustes > Bateria > Saúde da Bateria."
    )
    r = validar_saida(texto)
    assert r.texto == texto
    assert r.correcoes == ()
    curta = "Qual é a saúde da bateria? Você pode conferir em Ajustes > Bateria > Saúde da Bateria."
    assert validar_saida(curta).texto == curta
    em_paragrafos = "Qual capacidade você prefere?\n\nTemos 128GB e 256GB."
    assert validar_saida(em_paragrafos).texto == em_paragrafos
