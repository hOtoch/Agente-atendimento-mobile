"""Elogio da escolha: frase curta ligada a um atributo real do item (sem IO).

6a rodada real (2026-12-01): o juiz reprovou "aprovacao_da_escolha" em varios casos; a IA so
descrevia o aparelho escolhido. O codigo monta o elogio com o que o item tem de verdade.
"""

from __future__ import annotations

import pytest

from app.domain.elogio import aprova_a_escolha, elogio_do_item


def test_seminovo_com_bateria_alta_elogia_a_bateria() -> None:
    frase = elogio_do_item(capacidade_gb=128, condicao="seminovo", bateria_pct=94, cor="Roxo")
    assert frase == "Ótima escolha: a bateria em 94% está ótima."


def test_capacidade_grande_elogia_o_espaco() -> None:
    frase = elogio_do_item(capacidade_gb=256, condicao="seminovo", bateria_pct=85, cor=None)
    assert frase == "Ótima escolha: os 256GB dão espaço de sobra."


def test_novo_elogia_estar_sem_uso() -> None:
    frase = elogio_do_item(capacidade_gb=128, condicao="novo", bateria_pct=None, cor="Preto")
    assert frase == "Ótima escolha: ele é novo, sem uso nenhum."


def test_sem_atributo_forte_elogia_a_cor() -> None:
    frase = elogio_do_item(capacidade_gb=128, condicao="seminovo", bateria_pct=85, cor="Azul")
    assert frase == "Ótima escolha: a cor azul é muito bonita."


def test_sem_nada_fica_so_a_aprovacao() -> None:
    frase = elogio_do_item(capacidade_gb=None, condicao=None, bateria_pct=None, cor=None)
    assert frase == "Ótima escolha!"


def test_cliente_informal_recebe_a_versao_leve() -> None:
    frase = elogio_do_item(
        capacidade_gb=256, condicao="novo", bateria_pct=None, cor=None, leve=True
    )
    assert frase == "Boa escolha! Os 256GB dão espaço de sobra."


@pytest.mark.parametrize(
    "texto",
    [
        "Boa escolha: o iPhone 16 tem 128GB.",
        "Ótima escolha, mano!",
        "Excelente escolha. Você vai dar um usado na troca?",
        "Mandou bem! Vai dar um usado na troca?",
        "Acertou em cheio, esse tem bateria ótima.",
    ],
)
def test_texto_que_ja_aprova(texto: str) -> None:
    assert aprova_a_escolha(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "A única opção disponível é o iPhone 14 seminovo de 256GB. Vai dar um usado na troca?",
        "Temos o iPhone 16 novo nestas capacidades: 128GB e 256GB. Qual prefere?",
    ],
)
def test_texto_que_so_descreve(texto: str) -> None:
    assert not aprova_a_escolha(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "A cor é muito elegante.",
        "A câmera é excelente, tira fotos lindas.",
        "Ótima opção, esse tem bateria em 89%.",
        "A bateria está ótima nesse.",
        "A cor azul é linda!",
    ],
)
def test_elogio_a_atributo_aprova_a_escolha(texto: str) -> None:
    """Eval real de 2026-12-04 (roteiro `formal`): "A cor é muito elegante." era elogio, mas o
    codigo nao reconheceu e acrescentou outro."""
    assert aprova_a_escolha(texto)


@pytest.mark.parametrize(
    "texto",
    [
        "A cor é Titânio Azul e a bateria está em 89%.",
        "A câmera tem 48 megapixels. Vai dar um usado na troca?",
        "Tem boa opção de parcelamento em até 18x.",
    ],
)
def test_atributo_sem_elogio_nao_aprova(texto: str) -> None:
    assert not aprova_a_escolha(texto)
