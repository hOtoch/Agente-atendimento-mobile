"""Anonimizacao do trecho guardado com a violacao (spec 013, T1)."""

from __future__ import annotations

from app.domain.anonimizar import anonimizar


def test_troca_telefone_email_cpf_cartao_e_nome():
    texto = (
        "Oi, aqui é o João Silva, meu zap é (11) 98765-4321, email joao.silva@gmail.com, "
        "CPF 529.982.247-25 e cartão 4111 1111 1111 1111"
    )
    saida = anonimizar(texto, ["João Silva"])
    assert "[telefone]" in saida and "98765" not in saida
    assert "[email]" in saida and "gmail" not in saida
    assert "[cpf]" in saida and "529.982" not in saida
    assert "[cartao]" in saida and "4111" not in saida
    assert "[cliente]" in saida and "João" not in saida and "Silva" not in saida


def test_telefone_com_mais_55_e_sem_formatacao():
    assert anonimizar("me chama +55 11 91234-5678") == "me chama [telefone]"
    assert anonimizar("5511912345678") == "[telefone]"
    assert anonimizar("11912345678 obrigado") == "[telefone] obrigado"


def test_cpf_sem_pontuacao_valido():
    assert anonimizar("cpf 52998224725") == "cpf [cpf]"


def test_nome_sem_caixa_nem_acento_e_palavra_inteira():
    saida = anonimizar("joao, o JOÃO disse; pedido do joaozinho", ["João"])
    assert saida == "[cliente], o [cliente] disse; pedido do joaozinho"


def test_nome_composto_vira_um_so_marcador():
    assert anonimizar("Fala Maria da Silva!", ["Maria da Silva"]) == "Fala [cliente]!"


def test_nao_mexe_em_valores_nem_em_texto_sem_dado_pessoal():
    texto = "O iPhone 15 de 128gb sai por R$ 4.299,00 ou 12x de R$ 399,92"
    assert anonimizar(texto, ["Ana"]) == texto


def test_valor_alto_em_reais_nao_vira_telefone():
    texto = "Total R$ 12.345.678,00"
    assert anonimizar(texto) == texto


def test_cartao_ja_mascarado_vira_marcador():
    assert anonimizar("cartao •••• 1111") == "cartao [cartao]"


def test_nomes_vazios_ou_curtos_sao_ignorados():
    assert anonimizar("E ai, tudo bem?", ["", "  ", "e"]) == "E ai, tudo bem?"
