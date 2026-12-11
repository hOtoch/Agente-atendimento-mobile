"""Credencial do Mercado Phone de uma loja (spec 025).

O dono cola o link MCP (`.../mcp/platform/?key=mpl_...`), o token `mpl_...` ou a chave `mpk_...`.
O token vai na query `key`; a chave, no header `X-API-Key`. O valor nunca aparece em `repr`/`str`.
"""

from __future__ import annotations

import string
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import parse_qs, urlsplit

HOST_MERCADOPHONE = "platform.mercadophone.tech"
PREFIXO_TOKEN = "mpl_"
PREFIXO_CHAVE = "mpk_"
_CORPO_MIN = 8
_CORPO_MAX = 256
_ALFABETO = frozenset(string.ascii_letters + string.digits + "_-")

MENSAGEM_INVALIDA = "Cole o link MCP ou a chave que o Mercado Phone mostrou"


class TipoCredencial(StrEnum):
    TOKEN_LINK = "token_link"  # mpl_..., vai na query `key`
    CHAVE = "chave"  # mpk_..., vai no header X-API-Key


class CredencialInvalida(ValueError):
    """Texto colado que nao e link MCP, token `mpl_` nem chave `mpk_` (a mensagem vai ao painel)."""

    def __init__(self) -> None:
        super().__init__(MENSAGEM_INVALIDA)


@dataclass(frozen=True, slots=True, repr=False)
class CredencialMercadoPhone:
    tipo: TipoCredencial
    valor: str  # nunca aparece em repr/str (mostra "mpl_****")

    def mascarada(self) -> str:
        prefixo = PREFIXO_CHAVE if self.tipo is TipoCredencial.CHAVE else PREFIXO_TOKEN
        return f"{prefixo}****"

    def __repr__(self) -> str:
        return f"CredencialMercadoPhone(tipo={self.tipo.value!r}, valor={self.mascarada()!r})"

    def __str__(self) -> str:
        return self.mascarada()


def _corpo_valido(valor: str, prefixo: str) -> bool:
    if not valor.startswith(prefixo):
        return False
    corpo = valor[len(prefixo) :]
    return _CORPO_MIN <= len(corpo) <= _CORPO_MAX and all(c in _ALFABETO for c in corpo)


def _token_do_link(texto: str) -> str:
    try:
        partes = urlsplit(texto)
        porta = partes.port
    except ValueError:
        raise CredencialInvalida from None
    if (
        partes.scheme != "https"
        or partes.hostname != HOST_MERCADOPHONE
        or porta is not None
        or partes.username is not None
        or partes.password is not None
    ):
        raise CredencialInvalida
    valores = parse_qs(partes.query).get("key", [])
    if len(valores) != 1:
        raise CredencialInvalida
    return valores[0]


def interpretar_credencial(texto: str) -> CredencialMercadoPhone:
    """Aceita o link MCP (https://platform.mercadophone.tech/...?key=mpl_...), `mpl_...` ou
    `mpk_...`, com espacos nas pontas. Corpo do token: `[A-Za-z0-9_-]`, 8 a 256 caracteres.
    Outro host, outro prefixo, vazio ou texto qualquer levantam `CredencialInvalida`."""
    limpo = texto.strip()
    if limpo.lower().startswith(("http://", "https://")):
        token = _token_do_link(limpo)
        if not _corpo_valido(token, PREFIXO_TOKEN):
            raise CredencialInvalida
        return CredencialMercadoPhone(TipoCredencial.TOKEN_LINK, token)
    if _corpo_valido(limpo, PREFIXO_TOKEN):
        return CredencialMercadoPhone(TipoCredencial.TOKEN_LINK, limpo)
    if _corpo_valido(limpo, PREFIXO_CHAVE):
        return CredencialMercadoPhone(TipoCredencial.CHAVE, limpo)
    raise CredencialInvalida
