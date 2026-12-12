"""Midia que a IA nao abre (spec 031): video, localizacao, contato, figurinha e reacao.

O canal grava a mensagem como texto-marcador (`[cliente enviou um vídeo]`) e o dominio decide o
que fazer: video, localizacao e contato vao ao vendedor (a IA nao consegue ler); figurinha e
reacao so merecem resposta quando sao a primeira coisa que o cliente manda (a IA cumprimenta).
Funcoes puras, sem IO.
"""

from __future__ import annotations

from enum import StrEnum


class TipoNaoSuportado(StrEnum):
    VIDEO = "video"
    LOCALIZACAO = "localizacao"
    CONTATO = "contato"
    FIGURINHA = "figurinha"
    REACAO = "reacao"


class AcaoMidia(StrEnum):
    TRANSFERIR = "transferir"
    """A IA atende: a conversa vai ao vendedor e o cliente recebe a frase fixa."""
    AVISAR = "avisar"
    """O vendedor atende: ele e avisado de novo, sem transferencia nova."""
    ATENDER = "atender"
    """Figurinha/reacao como 1a mensagem: turno normal (a IA cumprimenta)."""
    IGNORAR = "ignorar"


_MARCADOR: dict[TipoNaoSuportado, str] = {
    TipoNaoSuportado.VIDEO: "[cliente enviou um vídeo]",
    TipoNaoSuportado.LOCALIZACAO: "[cliente enviou uma localização]",
    TipoNaoSuportado.CONTATO: "[cliente enviou um contato]",
    TipoNaoSuportado.FIGURINHA: "[cliente enviou uma figurinha]",
    TipoNaoSuportado.REACAO: "[cliente reagiu a uma mensagem]",
}
_POR_MARCADOR = {texto: tipo for tipo, texto in _MARCADOR.items()}

_NOME: dict[TipoNaoSuportado, str] = {
    TipoNaoSuportado.VIDEO: "vídeo",
    TipoNaoSuportado.LOCALIZACAO: "localização",
    TipoNaoSuportado.CONTATO: "contato",
    TipoNaoSuportado.FIGURINHA: "figurinha",
    TipoNaoSuportado.REACAO: "reação",
}

_SO_O_VENDEDOR_ABRE = (
    TipoNaoSuportado.VIDEO,
    TipoNaoSuportado.LOCALIZACAO,
    TipoNaoSuportado.CONTATO,
)


def marcador(tipo: TipoNaoSuportado) -> str:
    """Texto gravado no lugar da midia (o que a IA, o painel e o vendedor leem)."""
    return _MARCADOR[tipo]


def ler_marcador(texto: str) -> TipoNaoSuportado | None:
    """Inverso de `marcador`; None se o texto nao for um marcador."""
    return _POR_MARCADOR.get(texto.strip())


def nome_do_tipo(tipo: TipoNaoSuportado) -> str:
    """Nome para frases ao vendedor ("vídeo", "localização")."""
    return _NOME[tipo]


def acao_para_midia(tipo: TipoNaoSuportado, *, primeira_mensagem: bool, dono_ia: bool) -> AcaoMidia:
    if tipo in _SO_O_VENDEDOR_ABRE:
        return AcaoMidia.TRANSFERIR if dono_ia else AcaoMidia.AVISAR
    return AcaoMidia.ATENDER if primeira_mensagem else AcaoMidia.IGNORAR
