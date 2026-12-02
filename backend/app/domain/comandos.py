"""Comandos que o cliente digita no proprio canal (`/reset`, `/ia`).

So vale quando a mensagem inteira e o comando (ignorando espacos e caixa): uma frase que cita o
comando ("me explica o /reset") e conversa normal.
"""

from __future__ import annotations

from enum import StrEnum


class ComandoCliente(StrEnum):
    RESET = "reset"
    """Apaga a conversa (lead, mensagens e memoria da IA) e recomeca do zero."""
    IA = "ia"
    """Devolve a conversa a IA (inclusive de "aguardando vendedor")."""


_POR_TEXTO = {"/reset": ComandoCliente.RESET, "/ia": ComandoCliente.IA}


def comando_do_cliente(texto: str | None) -> ComandoCliente | None:
    """O comando que a mensagem inteira representa, ou None se for conversa."""
    if not texto:
        return None
    return _POR_TEXTO.get(texto.strip().casefold())
