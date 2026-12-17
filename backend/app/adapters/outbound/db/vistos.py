"""Vistos por login e a leitura da pendencia (spec 047), em Postgres.

Todas as consultas sao por loja, uma por tipo de dado (nada de consulta por card). O gatilho
`leads_atribuicao` (migration 0032) grava `leads.vendedor_atribuido_em`; aqui so se le.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.models import Conversa, Lead, LeadVisto, Mensagem, UsuarioRow
from app.application.painel.portas import AUTOR_CLIENTE, DadosPendencia


class VistosLeadSql:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def marcar_visto(
        self, loja_id: UUID, lead_id: UUID, usuario_id: UUID, em: datetime
    ) -> None:
        """Upsert do visto; `GREATEST` garante que ele nunca volta no tempo."""
        # o lead e da loja (a rota ja conferiu); a FK barra um lead que sumiu no meio
        insercao = insert(LeadVisto).values(lead_id=lead_id, usuario_id=usuario_id, visto_em=em)
        await self._session.execute(
            insercao.on_conflict_do_update(
                index_elements=[LeadVisto.lead_id, LeadVisto.usuario_id],
                set_={"visto_em": func.greatest(LeadVisto.visto_em, insercao.excluded.visto_em)},
            )
        )
        await self._session.commit()

    async def dados_de_pendencia(
        self, loja_id: UUID, *, usuario_id: UUID, gerente: bool
    ) -> DadosPendencia:
        vendedor_do_login = (
            await self._session.execute(
                select(UsuarioRow.vendedor_id).where(
                    UsuarioRow.id == usuario_id, UsuarioRow.loja_id == loja_id
                )
            )
        ).scalar_one_or_none()

        vistos_do_login = {
            lead: em
            for lead, em in (
                await self._session.execute(
                    select(LeadVisto.lead_id, LeadVisto.visto_em)
                    .join(Lead, Lead.id == LeadVisto.lead_id)
                    .where(Lead.loja_id == loja_id, LeadVisto.usuario_id == usuario_id)
                )
            )
        }

        vistos_dos_donos: dict[UUID, datetime] = {}
        vendedores_com_login: frozenset[UUID] = frozenset()
        if gerente:
            # o visto do login do vendedor atribuido a cada conversa (um login por vendedor)
            vistos_dos_donos = {
                lead: em
                for lead, em in (
                    await self._session.execute(
                        select(LeadVisto.lead_id, LeadVisto.visto_em)
                        .join(Lead, Lead.id == LeadVisto.lead_id)
                        .join(
                            UsuarioRow,
                            and_(
                                UsuarioRow.id == LeadVisto.usuario_id,
                                UsuarioRow.vendedor_id == Lead.vendedor_id,
                            ),
                        )
                        .where(Lead.loja_id == loja_id)
                    )
                )
            }
            vendedores_com_login = frozenset(
                vendedor
                for vendedor in (
                    await self._session.execute(
                        select(UsuarioRow.vendedor_id).where(
                            UsuarioRow.loja_id == loja_id,
                            UsuarioRow.vendedor_id.is_not(None),
                            UsuarioRow.ativo.is_(True),
                        )
                    )
                ).scalars()
                if vendedor is not None
            )

        mensagens: dict[UUID, list[datetime]] = defaultdict(list)
        if vendedor_do_login is not None:
            # so as conversas dele, e so o que veio depois do visto (ou da atribuicao): sem
            # visto e sem hora de atribuicao (atribuicao antiga) nada conta
            linhas = await self._session.execute(
                select(Conversa.lead_id, Mensagem.criado_em)
                .join(Conversa, Conversa.id == Mensagem.conversa_id)
                .join(Lead, Lead.id == Conversa.lead_id)
                .outerjoin(
                    LeadVisto,
                    and_(LeadVisto.lead_id == Lead.id, LeadVisto.usuario_id == usuario_id),
                )
                .where(
                    Lead.loja_id == loja_id,
                    Lead.vendedor_id == vendedor_do_login,
                    Mensagem.autor == AUTOR_CLIENTE,
                    Mensagem.criado_em
                    > func.coalesce(LeadVisto.visto_em, Lead.vendedor_atribuido_em),
                )
                .order_by(Mensagem.criado_em)
            )
            for lead, em in linhas:
                mensagens[lead].append(em)

        return DadosPendencia(
            vendedor_do_login=vendedor_do_login,
            vistos_do_login=vistos_do_login,
            vistos_dos_donos=vistos_dos_donos,
            vendedores_com_login=vendedores_com_login,
            mensagens_cliente=mensagens,
        )
