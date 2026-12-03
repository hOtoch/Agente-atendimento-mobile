"""Remocao de emoji pelo codigo (M18, #180): "emojis: nenhum" da loja vale sempre.

Conjunto tratado como emoji (e so ele): pictogramas e emoticons (U+1F300-1FAFF), bandeiras e
letras circuladas (U+1F000-1F2FF), simbolos diversos e dingbats (U+2600-27BF, ex.: coracao, check,
estrela, telefone), setas e quadrados emoji (U+2B05-2B07, U+2B1B-2B1C, U+2B50, U+2B55,
U+2934-2935), relogios e controles de midia (U+231A-231B, U+2328, U+23CF, U+23E9-23FA), sinais
(U+203C, U+2049), U+24C2, U+25AA-25FE, U+3030, U+303D, U+3297, U+3299, mais
o ZWJ, o seletor de emoji (U+FE0F), a marca de teclado (U+20E3) e as tags de bandeira regional.
Ficam intactos: letras com acento, digitos, "*negrito*", o marcador "•", travessao, setas comuns
(U+2190-21FF), aspas, simbolos de moeda e "®", "©", "™".
"""

from __future__ import annotations

import pytest

from app.application.agente.texto_resposta import (
    SEM_EMOJI,
    ContextoSaida,
    sem_emoji,
    validar_saida,
)


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("Oi 😍", "Oi"),
        ("Oi 😍!", "Oi!"),
        ("😍 Oi", "Oi"),
        ("Oi 😍 tudo bem?", "Oi tudo bem?"),
        ("Oi😍tudo", "Oi tudo"),
        ("Fechado ✅", "Fechado"),
        ("Com amor ❤️", "Com amor"),
        ("Pode vir 👍🏽 que a gente espera", "Pode vir que a gente espera"),
        ("Família 👨‍👩‍👧 toda", "Família toda"),
        ("Brasil 🇧🇷 ok", "Brasil ok"),
        ("Nota 1️⃣ ok", "Nota ok"),
        ("☎️ Ligue", "Ligue"),
        ("😍😍😍", ""),
        ("Oi 😍 😍 😍 tchau", "Oi tchau"),
    ],
)
def test_sem_emoji_remove(entrada: str, esperado: str) -> None:
    assert sem_emoji(entrada) == esperado


@pytest.mark.parametrize(
    "texto",
    [
        "Olá, tudo bem? Já já eu te respondo.",
        "*iPhone 15 Pro* de 256 GB: ótimo estado",
        "• 128 GB\n• 256 GB\n• 512 GB",
        "Preço: R$ 4.500,00 — à vista (10x sem juros)",
        "Setas → e ← e ↔ ficam; ® © ™ também",
        "Cobertura: 12 meses de garantia #1 * 2",
        "Ação, coração, ç, ã, ü",
    ],
)
def test_sem_emoji_preserva_texto_negrito_lista_e_acentos(texto: str) -> None:
    assert sem_emoji(texto) == texto


def test_sem_emoji_preserva_negrito_e_lista_com_emoji_em_volta() -> None:
    texto = "*Ficha do pedido* 📱\n• iPhone 15 Pro 256 GB ✅\n• Cor: Preto 🖤\n\nPode confirmar? 😊"
    assert sem_emoji(texto) == (
        "*Ficha do pedido*\n• iPhone 15 Pro 256 GB\n• Cor: Preto\n\nPode confirmar?"
    )


def test_sem_emoji_linha_so_de_emoji_some_sem_deixar_buraco() -> None:
    assert sem_emoji("Oi!\n\n😍\n\nTudo bem?") == "Oi!\n\nTudo bem?"


def test_sem_emoji_nao_deixa_espaco_sobrando_antes_de_pontuacao() -> None:
    assert sem_emoji("Pronto 😊, até logo 👋.") == "Pronto, até logo."


def test_validar_saida_so_remove_emoji_quando_o_contexto_pede() -> None:
    assert validar_saida("Oi 😍").texto == "Oi 😍"
    assert validar_saida("Oi 😍", ContextoSaida()).texto == "Oi 😍"
    assert ContextoSaida().sem_emoji is False


def test_sem_emoji_no_contexto_remove_e_registra_a_correcao() -> None:
    r = validar_saida("Oi, tudo bem? 😍", ContextoSaida(sem_emoji=True))
    assert r.texto == "Oi, tudo bem?"
    assert r.correcoes == (SEM_EMOJI,)
    assert SEM_EMOJI == "sem_emoji"


def test_sem_emoji_sem_emoji_no_texto_nao_registra_correcao() -> None:
    r = validar_saida("Oi, tudo bem?", ContextoSaida(sem_emoji=True))
    assert r.texto == "Oi, tudo bem?"
    assert r.correcoes == ()


def test_sem_emoji_vale_tambem_para_a_mensagem_pronta_do_fechamento() -> None:
    fechamento = "*Acordo fechado!* ✅\nEndereço: Rua das Palmeiras, 123 📍"
    r = validar_saida(fechamento, ContextoSaida(sem_emoji=True, fechamento=fechamento))
    assert r.texto == "*Acordo fechado!*\nEndereço: Rua das Palmeiras, 123"
    assert r.correcoes == (SEM_EMOJI,)


def test_sem_emoji_convive_com_as_outras_correcoes() -> None:
    r = validar_saida("Fechamos; vem aí 😍", ContextoSaida(sem_emoji=True))
    assert "😍" not in r.texto
    assert ";" not in r.texto
    assert set(r.correcoes) == {"sem_ponto_e_virgula", SEM_EMOJI}
