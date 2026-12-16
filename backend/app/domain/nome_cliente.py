"""Primeiro nome do cliente a partir do nome do perfil do WhatsApp (spec 028).

O perfil e texto livre: pode ter emoji, sobrenome, nome de loja ou so um numero. O codigo decide
se parece nome de pessoa; so entao a IA chama o cliente por ele. Sem nome valido, devolve `None`
e a IA pergunta uma vez como pode chama-lo.

Nenhum valor (preco, proposta, troca, desconto) sai antes do nome (spec 048): a IA pergunta uma
vez, depois do aparelho confirmado; sem resposta, os valores liberam na mensagem seguinte.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

_MIN_LETRAS: Final = 2
_MAX_LETRAS: Final = 30

# palavras que mostram que o perfil e de empresa ou de um papel, nao de uma pessoa
_PALAVRAS_DE_EMPRESA: Final = frozenset(
    {
        "loja", "lojas", "store", "shop", "stores", "assistencia", "tecnica", "celular",
        "celulares", "cell", "cells", "phone", "phones", "imports", "import", "importados",
        "oficial", "ltda", "me", "mei", "eireli", "acessorios", "atacado", "varejo",
        "distribuidora", "eletronicos", "informatica", "telecom", "mobile", "tech",
        "multimarcas", "seminovos", "atendimento", "vendas", "suporte", "empresa", "comercial",
        "iphone", "iphones", "apple", "samsung", "xiaomi", "motorola",
    }
)  # fmt: skip

# palavras que nao sao nome proprio ("Pai do Joao", "Meu Cel", "Cliente")
_PALAVRAS_GENERICAS: Final = frozenset(
    {
        "eu", "meu", "minha", "pai", "mae", "amor", "vida", "bebe", "cliente", "contato",
        "usuario", "user", "whatsapp", "wpp", "zap", "bot", "pessoal", "sem", "nome",
        "www", "http", "https", "com", "br",
    }
)  # fmt: skip

_TITULOS: Final = frozenset({"dr", "dra", "sr", "sra", "srta", "prof", "profa", "dona", "seu"})

_PALAVRA = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*")


def _sem_acento(texto: str) -> str:
    base = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in base if not unicodedata.combining(c)).lower()


def _capitalizar(palavra: str) -> str:
    """Tudo em maiusculas ou tudo em minusculas vira `Nome`; misto ("McDonald", "D'Avila") fica."""
    if palavra.isupper() or palavra.islower():
        return "-".join(
            "'".join(p[:1].upper() + p[1:].lower() for p in parte.split("'"))
            for parte in palavra.split("-")
        )
    return palavra


def primeiro_nome_do_perfil(perfil: str | None) -> str | None:
    """O primeiro nome do perfil sem emoji ou simbolo, ou `None` se nao parece nome de pessoa.

    Devolve `None` quando o perfil tem digito, palavra de empresa ou generica ("Loja do Ze",
    "Assistencia 24h", "Pai do Joao"), ou quando a primeira palavra tem menos de 2 letras.
    """
    if not perfil or not perfil.strip():
        return None
    if any(c.isdigit() for c in perfil) or "@" in perfil:
        return None
    palavras = _PALAVRA.findall(perfil)
    normalizadas = [_sem_acento(p) for p in palavras]
    partes = {parte for p in normalizadas for parte in re.split(r"['’-]", p)}
    if partes & (_PALAVRAS_DE_EMPRESA | _PALAVRAS_GENERICAS):
        return None
    for palavra, norma in zip(palavras, normalizadas, strict=True):
        if norma in _TITULOS:
            continue
        letras = sum(c.isalpha() for c in palavra)
        if not _MIN_LETRAS <= letras <= _MAX_LETRAS:
            return None
        return _capitalizar(palavra)
    return None


def valores_liberados(
    *, nome_conhecido: bool, nome_pedido_na_mensagem: int | None, mensagens_cliente: int
) -> bool:
    """Um valor (preco, proposta, troca, sugestoes com preco, desconto) pode sair?

    Sim com o nome conhecido, ou se o nome ja foi pedido e o cliente mandou ao menos uma mensagem
    depois (`mensagens_cliente > nome_pedido_na_mensagem`). O nome e pedido uma vez so.
    """
    if nome_conhecido:
        return True
    return nome_pedido_na_mensagem is not None and mensagens_cliente > nome_pedido_na_mensagem


def nome_a_pedir(*, nome_conhecido: bool, nome_pedido_na_mensagem: int | None) -> bool:
    """Falta pedir o nome: ele e desconhecido e nunca foi pedido."""
    return not nome_conhecido and nome_pedido_na_mensagem is None
