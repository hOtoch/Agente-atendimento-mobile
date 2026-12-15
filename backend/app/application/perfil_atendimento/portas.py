"""Portas do perfil de atendimento da loja."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from app.domain.perfil_atendimento import NovaVersao, PerfilAtendimento, VersaoPerfil


class RepositorioPerfis(Protocol):
    async def travar_loja(self, loja_id: UUID) -> None:
        """Serializa quem mexe nas versoes da loja ate o fim da transacao.

        Quem vai ler as versoes anteriores para substitui-las chama antes, para que dois
        envios simultaneos nao deixem as duas versoes novas vivas. Quem esperou a trava ve,
        nas leituras seguintes, o que o outro gravou.
        """
        ...

    async def criar_versao(self, loja_id: UUID, nova: NovaVersao) -> VersaoPerfil:
        """Grava a versao com o proximo numero da loja (1, 2, ...) e a data de criacao."""
        ...

    async def obter(self, versao_id: UUID) -> VersaoPerfil | None: ...

    async def versoes(self, loja_id: UUID) -> list[VersaoPerfil]:
        """Todas as versoes da loja, a mais recente primeiro."""
        ...

    async def salvar(self, versao: VersaoPerfil) -> None:
        """Persiste situacao, motivo e datas (as respostas e o aceite nunca mudam)."""
        ...

    async def em_uso(self) -> list[tuple[UUID, VersaoPerfil]]:
        """(loja_id, versao) da versao aprovada mais recente de cada loja que tem uma."""
        ...

    async def da_mensagem(self, mensagem_id: UUID) -> VersaoPerfil | None:
        """A versao que valia na mensagem (`mensagens.perfil_versao_id`); None = a mensagem
        saiu sem perfil. Levanta `MensagemNaoEncontrada` se a mensagem nao existe."""
        ...

    async def definir_ativo(self, loja_id: UUID, ativo: bool) -> None: ...

    async def ativo(self, loja_id: UUID) -> bool:
        """O perfil da loja esta ligado? Padrao True."""
        ...


class MensagemNaoEncontrada(Exception):
    """Nao ha mensagem com esse id."""


class LeitorPerfilAtivo(Protocol):
    async def perfil_ativo(self, loja_id: UUID) -> PerfilAtendimento | None:
        """O perfil em vigor (aprovado mais recente e ativo) ou None = vale o padrao."""
        ...
