"""Limpeza deterministica do texto que o modelo devolve antes de ir ao cliente."""

from __future__ import annotations

import pytest

from app.application.agente.texto_resposta import pergunta_no_fim, sem_repeticao, uma_pergunta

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


# --- uma pergunta por mensagem -------------------------------------------------------------


def test_pergunta_reescrita_numa_segunda_linha_sai_e_fica_so_a_primeira() -> None:
    """Caso real (gpt-4.1-mini): a mesma pergunta duas vezes, com palavras diferentes."""
    texto = (
        "Temos iPhone 15 Pro seminovo com 128GB, 256GB e 512GB de armazenamento. "
        "Qual dessas capacidades você prefere?\n"
        "Qual capacidade você prefere para o iPhone 15 Pro seminovo: 128GB, 256GB ou 512GB?"
    )
    assert uma_pergunta(texto) == (
        "Temos iPhone 15 Pro seminovo com 128GB, 256GB e 512GB de armazenamento. "
        "Qual dessas capacidades você prefere?"
    )


def test_segunda_pergunta_em_outro_paragrafo_tambem_sai() -> None:
    texto = "Anotado! Você tem aparelho para dar na troca?\n\nE quando pretende comprar?"
    assert uma_pergunta(texto) == "Anotado! Você tem aparelho para dar na troca?"


def test_linhas_sem_pergunta_depois_da_pergunta_ficam() -> None:
    texto = "Qual cor você prefere?\n\nTodas com garantia de 90 dias."
    assert uma_pergunta(texto) == texto


def test_lista_antes_da_pergunta_fica_inteira() -> None:
    texto = "Temos:\n- 128GB\n- 256GB\nQual você prefere?"
    assert uma_pergunta(texto) == texto


def test_texto_sem_pergunta_ou_com_uma_so_nao_muda() -> None:
    for texto in ("Fechado! 🎉\n\nObrigado pela preferência!", "Oi! Qual modelo você procura?"):
        assert uma_pergunta(texto) == texto


# --- uma pergunta por frase (M20, #206) --------------------------------------------------------


def test_uma_pergunta_na_mesma_linha_fica_a_primeira() -> None:
    """Evals reais de 2026-12-04 (roteiro `troca`): duas perguntas na mesma frase/linha."""
    texto = (
        "Fechou, pedido confirmado. Como você vai comprar hoje, prefere retirar na loja hoje? "
        "Que horário fica melhor?"
    )
    assert uma_pergunta(texto) == (
        "Fechou, pedido confirmado. Como você vai comprar hoje, prefere retirar na loja hoje?"
    )


def test_uma_pergunta_na_mesma_linha_com_o_texto_de_quer_24x() -> None:
    """Evals reais de 2026-12-04 (roteiro `quer_24x`): a retirada e o horario na mesma linha."""
    texto = (
        "Pedido confirmado! Pra retirar na loja, você consegue passar hoje? "
        "Se sim, qual horário fica melhor?"
    )
    assert uma_pergunta(texto) == (
        "Pedido confirmado! Pra retirar na loja, você consegue passar hoje?"
    )


def test_uma_pergunta_bateria_e_print() -> None:
    """Evals reais de 2026-12-04 (roteiro `troca`, WhatsApp): bateria e print na mesma linha."""
    texto = (
        "Anotei que tem algumas marquinhas leves na carcaça. Qual a saúde da bateria? "
        "Você consegue mandar um print?"
    )
    assert uma_pergunta(texto) == (
        "Anotei que tem algumas marquinhas leves na carcaça. Qual a saúde da bateria?"
    )


def test_frase_sem_pergunta_entre_duas_perguntas_fica() -> None:
    texto = "Qual a cor? Temos todas em estoque. E o armazenamento? Só pergunto isso."
    assert uma_pergunta(texto) == "Qual a cor? Temos todas em estoque. Só pergunto isso."


def test_segunda_pergunta_em_linhas_seguintes_com_frase_sem_pergunta_junto() -> None:
    texto = "Qual a cor?\nTemos todas. E o armazenamento?\n\nVeja a foto."
    assert uma_pergunta(texto) == "Qual a cor?\nTemos todas.\n\nVeja a foto."


@pytest.mark.parametrize(
    "texto",
    [
        "Oi, tudo bem? Qual modelo você procura?",
        "Oi! Tudo bem? Qual modelo você procura?",
        "Olá, tudo bom? Qual modelo você procura?",
        "Oi, tudo certo? Qual modelo você procura?",
        "Oi, como vai? Qual modelo você procura?",
        "Oi, beleza? Qual modelo você procura?",
        "Oi, tudo bem? 😊 Qual modelo você procura?",
        "Oi, tudo bem?\nQual modelo você procura?",
    ],
)
def test_cumprimento_antes_da_pergunta_nao_conta(texto: str) -> None:
    assert uma_pergunta(texto) == texto


def test_cumprimento_depois_da_pergunta_e_a_segunda_pergunta() -> None:
    assert uma_pergunta("Qual modelo você procura? Tudo bem?") == "Qual modelo você procura?"


def test_interrogacao_de_url_nao_e_pergunta() -> None:
    texto = "Veja em https://loja.com/a?id=3. Qual você prefere?"
    assert uma_pergunta(texto) == texto


# --- a pergunta vai para o fim (#111) ---------------------------------------------------------


def test_pergunta_no_meio_da_mensagem_vai_para_o_fim() -> None:
    texto = "Qual é a saúde da bateria? Você encontra em Ajustes > Bateria."
    assert (
        pergunta_no_fim(texto) == "Você encontra em Ajustes > Bateria. Qual é a saúde da bateria?"
    )


def test_pergunta_sozinha_no_paragrafo_vai_para_o_ultimo_paragrafo() -> None:
    texto = "Qual capacidade você prefere?\n\nTemos 128GB e 256GB."
    assert pergunta_no_fim(texto) == "Temos 128GB e 256GB.\n\nQual capacidade você prefere?"


def test_emoji_depois_da_pergunta_viaja_com_ela() -> None:
    texto = "Qual cor você prefere? 😊 Todas têm garantia."
    assert pergunta_no_fim(texto) == "Todas têm garantia. Qual cor você prefere? 😊"


@pytest.mark.parametrize(
    "texto",
    [
        "Temos o iPhone 15. Qual capacidade você prefere?",  # ja e a ultima
        "Temos o iPhone 15. Qual capacidade? Ou prefere o 16? Me diga.",  # duas perguntas
        "Veja em https://loja.exemplo/aparelho?id=3. Qual você prefere?",  # '?' de URL nao conta
        "Oi! Tudo certo por aí.",  # sem pergunta
        "Qual você prefere?\n- 128GB\n- 256GB",  # a lista pertence a pergunta
        "Qual você prefere?",
        "",
    ],
)
def test_pergunta_no_fim_nao_mexe_no_que_ja_esta_certo(texto: str) -> None:
    assert pergunta_no_fim(texto) == texto
