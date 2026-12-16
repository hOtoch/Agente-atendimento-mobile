"""O cliente escolheu o aparelho inteiro? (spec 048, EQ-343)

Caso de 2026-12-15: o cliente pediu "iphone 15 de 256gb", sobrou um aparelho so no estoque (Azul) e
a IA o deu como escolhido ("Tenho o iPhone 15 256GB Azul. Voce vai dar um aparelho usado na
troca?"). Quando foi a busca que completou a escolha, quem decide e o cliente: o codigo mostra a
opcao e pergunta se pode prosseguir. Dominio puro: sem IO.
"""

from __future__ import annotations

PERGUNTA_PROSSEGUIR = "Podemos prosseguir com essa opção?"
"""A pergunta que fecha o texto pronto da etapa `opcao_unica` (a busca completou a escolha)."""


def escolha_completa(
    *,
    capacidade_dita: bool,
    cor_dita: bool,
    condicao_dita: bool,
    condicoes_na_configuracao: int,
) -> bool:
    """O cliente escolheu o aparelho inteiro: disse a capacidade e a cor (nao "tanto faz") e, se a
    configuracao tem novo e seminovo, disse a condicao. True = a opcao unica e confirmada sem
    perguntar; False = foi a busca que completou a escolha (mostra e pergunta "podemos
    prosseguir?")."""
    if not (capacidade_dita and cor_dita):
        return False
    return condicao_dita or condicoes_na_configuracao <= 1
