"""Varredura da spec 054 (EQ-396): o prompt fixo (`sistema_base.md`) nao manda no tamanho da
resposta nem na pergunta, e descreve os retornos como o codigo os devolve hoje.

Revisao do PR #490: o prompt ainda dizia que o `texto_pronto` do preco traz "a pergunta da troca
no fim", que o status `confirmar` da leitura de imagem manda "fazer a `pergunta`" (o campo agora
e `leitura`) e carregava ordens de tamanho ("em uma frase", "meia frase", "frase curta"). Quem dita
a pergunta e o OBJETIVO DO TURNO (`domain/proximo_passo`); quem escreve o texto e o codigo. Esta
varredura falha se uma dessas frases voltar.
"""

from __future__ import annotations

import re

from app.application.agente.prompt import carregar_prefixo

PROIBIDOS = (
    "em uma frase",
    "meia frase",
    "frase curta",
    "a pergunta da troca no fim",
    "faça a `pergunta`",
    "uma pergunta só",
)


def test_prompt_fixo_nao_tem_ordem_de_tamanho_nem_pergunta_colada_na_ferramenta() -> None:
    prefixo = carregar_prefixo().lower()
    achados = [p for p in PROIBIDOS if p.lower() in prefixo]
    assert achados == [], f"o sistema_base.md voltou a ter: {achados}"


def test_a_leitura_da_imagem_vem_em_leitura() -> None:
    prefixo = carregar_prefixo()
    assert re.search(r"`status: confirmar`.*`leitura`", prefixo)


def test_texto_pronto_do_preco_traz_so_os_valores_e_a_pergunta_e_do_objetivo() -> None:
    prefixo = carregar_prefixo()
    preco = prefixo.split("Preço do aparelho:")[1].split("Juros, débito")[0]
    assert "pergunta da troca" not in preco
    assert "pergunta do objetivo do turno" in preco
