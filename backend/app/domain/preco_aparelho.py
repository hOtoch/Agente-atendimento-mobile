"""Quando o preco do aparelho pode sair (regra do M13: em ate 2 mensagens). Dominio puro.

O preco do APARELHO e liberado quando o produto esta definido OU o cliente pediu preco duas vezes.
O valor da troca e a proposta completa continuam exigindo a ficha completa
(`ficha.pode_passar_preco`).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

PEDIDOS_PARA_LIBERAR: Final = 2
"""Pedidos de preco do cliente que liberam o preco mesmo sem o produto definido."""

# Trechos que falam do valor da TROCA (o aparelho do cliente), nao do preco do aparelho novo.
_VALOR_DA_TROCA: Final = re.compile(
    r"\bquanto\s+vale\s+(?:o\s+|a\s+)?(?:meu|minha)\b"
    r"|\bvalor\s+(?:d[aeo]s?|na)\s+(?:minha\s+|meu\s+)?troca\b"
    r"|\bvalor\s+d[aeo]s?\s+(?:meu|minha|seu|sua)\s+\w+"
    r"|\bvalor\s+do\s+usado\b"
)
_PEDIDO: Final = re.compile(
    r"\bquanto\b(?!\s+tempo)"  # "quanto custa", "ta quanto", "quanto sai/fica"
    r"|\b(?:qnt|qto|qnto|qts)\b"
    r"|\bvalor(?:es)?\b"
    r"|\bpreco\w*"
    r"|\bcust(?:a|am|ando|aria|ar)\b"
    r"|\bsai\s+por\b"
)


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFD", texto)
    sem_acento = "".join(c for c in sem_acento if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", sem_acento.lower()).strip()


def pede_preco(texto: str) -> bool:
    """O cliente pediu preco? ("quanto", "qnt", "valor", "preco", "custa", "ta quanto", "sai por").

    Pergunta sobre o valor da troca ("quanto vale meu iPhone?"), prazo ("quanto tempo?") e
    parcelas ("em quantas vezes?") nao contam.
    """
    limpo = _normalizar(texto)
    if not limpo:
        return False
    sem_troca = _VALOR_DA_TROCA.sub(" ", limpo)
    return _PEDIDO.search(sem_troca) is not None


def liberar_preco_aparelho(produto_definido: bool, pedidos_de_preco: int) -> bool:
    """Produto definido (item confirmado, ou modelo + capacidade + condicao com item em estoque)
    ou `PEDIDOS_PARA_LIBERAR` pedidos de preco liberam o preco do aparelho."""
    return produto_definido or pedidos_de_preco >= PEDIDOS_PARA_LIBERAR
