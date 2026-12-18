"""O prompt fixo pede a voz de vendedora de loja (spec 056, T3).

Caso de 2026-12-17: a IA respondeu "O preto ficou confirmado: iPhone 17 256GB novo." (narrou o que
aconteceu na ferramenta) em vez de "Vou deixar anotado o iPhone 17 preto, novo". A regra vale para
toda a conversa e mora no prefixo estavel; o teto de tamanho fica em `test_prompt_metodo.py`.
"""

from __future__ import annotations

import re

from app.application.agente.prompt import carregar_prefixo


def test_prompt_pede_voz_de_vendedora_sobre_o_cliente_e_o_aparelho() -> None:
    prefixo = carregar_prefixo()
    assert "Fale como vendedora de loja" in prefixo
    assert "sobre o cliente e o aparelho" in prefixo


def test_campos_e_status_das_ferramentas_sao_internos() -> None:
    prefixo = carregar_prefixo()
    assert "campos e status das ferramentas são internos" in prefixo


def test_prompt_proibe_as_frases_de_sistema_do_caso_real() -> None:
    prefixo = carregar_prefixo()
    for frase in ('"ficou confirmado"', '"foi registrado"', '"faltam informações'):
        assert frase in prefixo, frase


def test_prompt_traz_o_exemplo_da_voz_de_loja() -> None:
    assert "Vou deixar anotado o iPhone 17 preto, lacrado" in carregar_prefixo()


def test_regra_da_voz_nao_da_ordem_de_tamanho() -> None:
    """Spec 054: nada de "em uma frase", "curto" etc. na regra nova."""
    prefixo = carregar_prefixo()
    inicio = prefixo.index("Fale como vendedora de loja")
    regra = prefixo[inicio : prefixo.index("\n", inicio)]
    assert not re.search(r"\b(curt[oa]s?|breve|uma frase|duas frases|poucas palavras)\b", regra)
