"""Regras da equipe por loja (spec 033): tipo de saida e a porta do repositorio.

Os casos de uso (listar para a loja, criar, editar, apagar) ficam aqui. O limite de 30 regras e
dos 300 caracteres e do dominio (`domain.apontamentos`): quem cria chama `travar_loja`, conta,
confere o limite e so entao grava (`criar_regra_conferida`). Quem comita e o chamador (a rota).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.application.config.modelos import LojaNaoEncontrada
from app.application.config.portas import RepositorioLojas
from app.domain.apontamentos import conferir_limite_regras, validar_regra


@dataclass(frozen=True, slots=True)
class RegraEquipe:
    id: UUID
    loja_id: UUID
    texto: str
    apontamento_id: UUID | None
    criado_por: UUID | None
    criado_em: datetime
    atualizado_em: datetime


class RepositorioRegrasEquipe(Protocol):
    async def travar_loja(self, loja_id: UUID) -> None:
        """Serializa quem cria regra na loja ate o fim da transacao (conta e grava sem corrida)."""
        ...

    async def listar(self, loja_id: UUID) -> list[RegraEquipe]:
        """Da mais antiga para a mais nova (ordem de criacao); a ordem entra assim no prompt."""
        ...

    async def contar(self, loja_id: UUID) -> int: ...

    async def criar(
        self,
        loja_id: UUID,
        texto: str,
        *,
        apontamento_id: UUID | None = None,
        criado_por: UUID | None = None,
    ) -> RegraEquipe: ...

    async def editar(self, loja_id: UUID, regra_id: UUID, texto: str) -> RegraEquipe | None:
        """`None` se nao existe ou e de outra loja."""
        ...

    async def apagar(self, loja_id: UUID, regra_id: UUID) -> bool:
        """`False` se nao existe ou e de outra loja."""
        ...


class RegraNaoEncontrada(Exception):
    def __init__(self, regra_id: object) -> None:
        super().__init__(f"regra da equipe nao encontrada: {regra_id}")
        self.regra_id = regra_id


async def criar_regra_conferida(
    regras: RepositorioRegrasEquipe,
    loja_id: UUID,
    texto: str,
    *,
    apontamento_id: UUID | None = None,
    criado_por: UUID | None = None,
) -> RegraEquipe:
    """Valida o texto, trava a loja, confere o limite e grava, na transacao de quem chama.

    `ApontamentoInvalido(campo="regra")` se o texto e vazio ou passa de 300 caracteres;
    `LimiteDeRegras` se a loja ja tem 30.
    """
    limpo = validar_regra(texto)
    await regras.travar_loja(loja_id)
    conferir_limite_regras(await regras.contar(loja_id))
    return await regras.criar(loja_id, limpo, apontamento_id=apontamento_id, criado_por=criado_por)


class CasosRegrasEquipe:
    """Regras da equipe por loja: a loja so le; a equipe (admin) cria, edita e apaga."""

    def __init__(self, regras: RepositorioRegrasEquipe, lojas: RepositorioLojas) -> None:
        self._regras = regras
        self._lojas = lojas

    async def listar_para_a_loja(self, loja_id: UUID) -> list[RegraEquipe]:
        """Leitura da propria loja (a autorizacao da rota ja garantiu que a loja e dela)."""
        return await self._regras.listar(loja_id)

    async def listar(self, loja_id: UUID) -> list[RegraEquipe]:
        await self._conferir_loja(loja_id)
        return await self._regras.listar(loja_id)

    async def criar(self, loja_id: UUID, texto: str, criado_por: UUID | None) -> RegraEquipe:
        await self._conferir_loja(loja_id)
        return await criar_regra_conferida(self._regras, loja_id, texto, criado_por=criado_por)

    async def editar(self, loja_id: UUID, regra_id: UUID, texto: str) -> RegraEquipe:
        regra = await self._regras.editar(loja_id, regra_id, validar_regra(texto))
        if regra is None:
            raise RegraNaoEncontrada(regra_id)
        return regra

    async def apagar(self, loja_id: UUID, regra_id: UUID) -> None:
        if not await self._regras.apagar(loja_id, regra_id):
            raise RegraNaoEncontrada(regra_id)

    async def _conferir_loja(self, loja_id: UUID) -> None:
        if not await self._lojas.existe(loja_id):
            raise LojaNaoEncontrada(loja_id)
