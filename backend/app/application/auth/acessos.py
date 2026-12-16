"""Gestao de acessos da loja (spec 046): o gerente da o login, redefine a senha e tira o acesso.

Os casos de uso nao fazem commit (o chamador faz). Toda mudanca que tira o login ou troca a senha
derruba as sessoes abertas dele: o papel que vive na sessao nunca fica velho.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from app.application.auth.contas import gerar_senha_aleatoria
from app.application.auth.modelos import Acesso, normalizar_email
from app.application.auth.portas import (
    HasherSenha,
    RepositorioAcessos,
    RepositorioUsuarios,
    Sessoes,
)
from app.application.config.modelos import ErroCampo, ErrosDeValidacao
from app.domain.acesso import Papel
from app.domain.equipe import pode_remover_gerente

MENSAGEM_EMAIL_COM_ACESSO = "Este e-mail já tem acesso"


class EmailJaTemAcesso(Exception):
    """E-mail de outra loja ou de um login ainda ativo."""

    def __init__(self) -> None:
        super().__init__(MENSAGEM_EMAIL_COM_ACESSO)


class VendedorJaTemAcesso(Exception):
    def __init__(self) -> None:
        super().__init__("Este vendedor já tem acesso")


class AcessoNaoEncontrado(Exception):
    """Login que nao existe ou nao e desta loja."""

    def __init__(self) -> None:
        super().__init__("Acesso não encontrado.")


class UltimoGerente(Exception):
    def __init__(self) -> None:
        super().__init__("A loja precisa de ao menos um gerente com acesso.")


@dataclass(frozen=True)
class AcessoCriado:
    acesso: Acesso
    senha_provisoria: str
    """Em texto: existe so para ser mostrada uma vez ao gerente."""


class CasosAcessos:
    def __init__(
        self,
        acessos: RepositorioAcessos,
        usuarios: RepositorioUsuarios,
        hasher: HasherSenha,
        sessoes: Sessoes,
    ) -> None:
        self._acessos = acessos
        self._usuarios = usuarios
        self._hasher = hasher
        self._sessoes = sessoes

    async def listar(self, loja_id: UUID) -> list[Acesso]:
        return await self._acessos.listar(loja_id)

    async def dar_acesso(
        self,
        loja_id: UUID,
        *,
        email: str,
        papel: Papel,
        vendedor_id: UUID | None = None,
        nome: str | None = None,
    ) -> AcessoCriado:
        email = normalizar_email(email)
        if "@" not in email or " " in email:
            raise ErrosDeValidacao([ErroCampo("email", "Informe um e-mail válido.")])
        nome = (nome or "").strip() or None
        if papel is Papel.VENDEDOR and vendedor_id is None:
            raise ErrosDeValidacao([ErroCampo("vendedor_id", "Escolha o vendedor.")])

        existente = await self._usuarios.obter_por_email(email)
        if existente is not None and (existente.loja_id != loja_id or existente.ativo):
            raise EmailJaTemAcesso

        if vendedor_id is not None:
            vendedor = await self._acessos.vendedor(loja_id, vendedor_id)
            if vendedor is None or not vendedor.ativo:
                raise ErrosDeValidacao([ErroCampo("vendedor_id", "Vendedor não encontrado.")])
            if vendedor.com_login_ativo:
                raise VendedorJaTemAcesso
            if papel is Papel.VENDEDOR:
                nome = nome or vendedor.nome
            await self._acessos.liberar_vendedor(
                vendedor_id, exceto=None if existente is None else existente.id
            )

        senha = gerar_senha_aleatoria()
        senha_hash = await self._hasher.gerar(senha)
        if existente is None:
            usuario = await self._usuarios.criar(
                loja_id,
                email,
                senha_hash,
                senha_provisoria=True,
                papel=papel,
                vendedor_id=vendedor_id,
                nome=nome,
            )
            usuario_id = usuario.id
        else:  # login inativo da mesma loja: volta com senha nova
            usuario_id = existente.id
            await self._acessos.reativar(
                usuario_id, senha_hash=senha_hash, papel=papel, vendedor_id=vendedor_id, nome=nome
            )
            await self._sessoes.encerrar_do_usuario(usuario_id)
        acesso = await self._acessos.obter(loja_id, usuario_id)
        assert acesso is not None
        return AcessoCriado(acesso=acesso, senha_provisoria=senha)

    async def redefinir_senha(self, loja_id: UUID, usuario_id: UUID) -> str:
        acesso = await self._acessos.obter(loja_id, usuario_id)
        if acesso is None or not acesso.ativo:
            raise AcessoNaoEncontrado
        senha = gerar_senha_aleatoria()
        await self._usuarios.atualizar_senha(
            usuario_id, await self._hasher.gerar(senha), senha_provisoria=True
        )
        await self._sessoes.encerrar_do_usuario(usuario_id)
        return senha

    async def tirar_acesso(self, loja_id: UUID, usuario_id: UUID) -> None:
        acesso = await self._acessos.obter(loja_id, usuario_id)
        if acesso is None:
            raise AcessoNaoEncontrado
        if not pode_remover_gerente(await self._acessos.gerentes_ativos(loja_id), usuario_id):
            raise UltimoGerente
        await self._usuarios.definir_ativo(usuario_id, False)
        await self._sessoes.encerrar_do_usuario(usuario_id)


class DesativarAcessosDeVendedores:
    """Gancho de "Minha loja > Vendedores": quem sai da lista perde o login de vendedor ligado a
    ele (e as sessoes). Login de gerente ligado ao vendedor nao e tocado."""

    def __init__(self, acessos: RepositorioAcessos, sessoes: Sessoes) -> None:
        self._acessos = acessos
        self._sessoes = sessoes

    async def __call__(self, loja_id: UUID, vendedor_ids: Sequence[UUID]) -> None:
        if not vendedor_ids:
            return
        for usuario_id in await self._acessos.desativar_de_vendedores(loja_id, vendedor_ids):
            await self._sessoes.encerrar_do_usuario(usuario_id)
