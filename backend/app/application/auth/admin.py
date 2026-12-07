"""Admin geral (login sem loja): conferencia de acesso e comandos do operador.

O admin e lido do banco a cada requisicao (nao vai para a sessao): desativar tira o acesso na
proxima chamada e encerra as sessoes abertas.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING
from uuid import UUID

from app.application.auth.contas import (
    EmailJaCadastrado,
    UsuarioNaoEncontrado,
    gerar_senha_aleatoria,
)
from app.application.auth.modelos import AdminNaoAutorizado, Usuario, normalizar_email

if TYPE_CHECKING:
    from app.application.auth.portas import HasherSenha, RepositorioUsuarios, Sessoes


@dataclass(frozen=True)
class ContaAdmin:
    usuario: Usuario
    senha: str
    """Senha provisoria em texto: existe so para ser mostrada uma vez ao operador."""


class ConferirAdmin:
    """O usuario existe, esta ativo e e admin; senao `AdminNaoAutorizado`."""

    def __init__(self, usuarios: RepositorioUsuarios) -> None:
        self._usuarios = usuarios

    async def __call__(self, usuario_id: UUID) -> None:
        usuario = await self._usuarios.obter_por_id(usuario_id)
        if usuario is None or not usuario.ativo or not usuario.admin:
            raise AdminNaoAutorizado


class GerirAdmins:
    """Comandos do operador (`scripts/admin.py`). O chamador faz o commit."""

    def __init__(
        self, usuarios: RepositorioUsuarios, hasher: HasherSenha, sessoes: Sessoes
    ) -> None:
        self._usuarios = usuarios
        self._hasher = hasher
        self._sessoes = sessoes

    async def criar(self, email: str) -> ContaAdmin:
        email = normalizar_email(email)
        if await self._usuarios.obter_por_email(email) is not None:
            raise EmailJaCadastrado(email)
        senha = gerar_senha_aleatoria()
        usuario = await self._usuarios.criar_admin(email, await self._hasher.gerar(senha))
        return ContaAdmin(usuario=usuario, senha=senha)

    async def listar(self) -> list[Usuario]:
        return await self._usuarios.listar_admins()

    async def desativar(self, email: str) -> None:
        admin = await self._admin(email)
        await self._usuarios.definir_ativo(admin.id, False)
        await self._sessoes.encerrar_do_usuario(admin.id)

    async def reativar(self, email: str) -> None:
        admin = await self._admin(email)
        await self._usuarios.definir_ativo(admin.id, True)

    async def _admin(self, email: str) -> Usuario:
        email = normalizar_email(email)
        usuario = await self._usuarios.obter_por_email(email)
        if usuario is None or not usuario.admin:  # login de loja nao se mexe por aqui
            raise UsuarioNaoEncontrado(email)
        return usuario
