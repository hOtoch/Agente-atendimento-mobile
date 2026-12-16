"""Leitura da mensagem que a loja quer apontar (porta `LeitorMensagens`, spec 033)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.models import Conversa, Lead, Mensagem
from app.application.apontamentos import MensagemApontavel


class LeitorMensagensApontaveisSql:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def obter(self, loja_id: UUID, mensagem_id: UUID) -> MensagemApontavel | None:
        """`None` se a mensagem nao existe ou e de outra loja."""
        linha = (
            await self._s.execute(
                select(Mensagem, Conversa.canal, Lead.telefone)
                .join(Conversa, Conversa.id == Mensagem.conversa_id)
                .join(Lead, Lead.id == Conversa.lead_id)
                .where(Mensagem.id == mensagem_id, Mensagem.loja_id == loja_id)
            )
        ).first()
        if linha is None:
            return None
        mensagem, canal_conversa, telefone = linha
        return MensagemApontavel(
            id=mensagem.id,
            loja_id=mensagem.loja_id,
            conversa_id=mensagem.conversa_id,
            autor=mensagem.autor,
            conteudo=mensagem.conteudo,
            canal=canal_conversa,
            telefone_lead=telefone,
        )

    async def lead_da_conversa(self, loja_id: UUID, conversa_id: UUID) -> UUID | None:
        """O lead dono da conversa; `None` se nao existe ou e de outra loja."""
        return (
            await self._s.execute(
                select(Conversa.lead_id).where(
                    Conversa.id == conversa_id, Conversa.loja_id == loja_id
                )
            )
        ).scalar_one_or_none()

    async def lead_da_mensagem(self, loja_id: UUID, mensagem_id: UUID) -> UUID | None:
        """O lead da conversa da mensagem; `None` se nao existe ou e de outra loja."""
        return (
            await self._s.execute(
                select(Conversa.lead_id)
                .join(Mensagem, Mensagem.conversa_id == Conversa.id)
                .where(Mensagem.id == mensagem_id, Mensagem.loja_id == loja_id)
            )
        ).scalar_one_or_none()
