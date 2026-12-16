"""`escolha_completa`: o cliente escolheu o aparelho inteiro? (spec 048, EQ-343)

Caso de 2026-12-15: o cliente pediu "iphone 15 de 256gb", sobrou um aparelho so no estoque (Azul) e
a IA o deu como escolhido. So conta como escolha completa o que o cliente disse: capacidade e cor
(nao "tanto faz") e, havendo novo e seminovo na configuracao, a condicao.
"""

from __future__ import annotations

import pytest

from app.domain.estoque_escolha import escolha_completa


@pytest.mark.parametrize(
    ("capacidade_dita", "cor_dita", "condicao_dita", "condicoes", "esperado"),
    [
        # disse capacidade e cor; so ha uma condicao na configuracao
        (True, True, False, 1, True),
        # disse tudo, inclusive a condicao
        (True, True, True, 2, True),
        (True, True, True, 1, True),
        # novo e seminovo na configuracao e ele nao disse a condicao
        (True, True, False, 2, False),
        # nao disse a cor (ou "tanto faz")
        (True, False, False, 1, False),
        (True, False, True, 2, False),
        # nao disse a capacidade
        (False, True, False, 1, False),
        (False, True, True, 2, False),
        # nao disse nada: a busca completou tudo
        (False, False, False, 1, False),
        (False, False, True, 1, False),
    ],
)
def test_tabela_da_escolha_completa(
    capacidade_dita: bool,
    cor_dita: bool,
    condicao_dita: bool,
    condicoes: int,
    esperado: bool,
) -> None:
    assert (
        escolha_completa(
            capacidade_dita=capacidade_dita,
            cor_dita=cor_dita,
            condicao_dita=condicao_dita,
            condicoes_na_configuracao=condicoes,
        )
        is esperado
    )
