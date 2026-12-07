"""Equipe (quem opera a plataforma): conferencia de acesso e comandos de marcar/desmarcar.

A marca fica em `usuarios.equipe` e e lida do banco a cada requisicao (nao vai para a sessao):
desmarcar tira o acesso na proxima chamada.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from app.application.auth.contas import UsuarioNaoEncontrado
from app.application.auth.modelos import EquipeNaoAutorizada, Usuario, normalizar_email

if TYPE_CHECKING:
    from app.application.auth.portas import RepositorioUsuarios


class ConferirEquipe:
    """O usuario existe, esta ativo e e da equipe; senao `EquipeNaoAutorizada`."""

    def __init__(self, usuarios: RepositorioUsuarios) -> None:
        self._usuarios = usuarios

    async def __call__(self, usuario_id: UUID) -> None:
        usuario = await self._usuarios.obter_por_id(usuario_id)
        if usuario is None or not usuario.ativo or not usuario.equipe:
            raise EquipeNaoAutorizada


class GerirEquipe:
    """Comandos do operador (`scripts/equipe.py`). O chamador faz o commit."""

    def __init__(self, usuarios: RepositorioUsuarios) -> None:
        self._usuarios = usuarios

    async def listar(self) -> list[Usuario]:
        return await self._usuarios.listar_equipe()

    async def marcar(self, email: str) -> None:
        await self._definir(email, True)

    async def desmarcar(self, email: str) -> None:
        await self._definir(email, False)

    async def _definir(self, email: str, equipe: bool) -> None:
        email = normalizar_email(email)
        usuario = await self._usuarios.obter_por_email(email)
        if usuario is None:
            raise UsuarioNaoEncontrado(email)
        await self._usuarios.definir_equipe(usuario.id, equipe)
