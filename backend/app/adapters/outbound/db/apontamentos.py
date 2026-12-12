"""Repositorio SQL dos apontamentos de erro da IA (porta em `application/apontamentos`, spec 033).

So `flush`/`execute`: quem comita e o chamador. Editar, retirar e decidir sao UPDATE/DELETE
condicionais a `situacao = 'pendente'` (nao dependem da linha em cache na sessao).
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import ColumnElement, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.models import (
    ApontamentoRow,
    Conversa,
    Lead,
    Loja,
)
from app.application.apontamentos import (
    Apontamento,
    ApontamentoDaFila,
    NovoApontamento,
    PaginaApontamentos,
    PaginaFila,
)
from app.domain.apontamentos import OrigemApontamento, SituacaoApontamento

_PENDENTE = SituacaoApontamento.PENDENTE.value


def _apontamento(row: ApontamentoRow) -> Apontamento:
    return Apontamento(
        id=row.id,
        loja_id=row.loja_id,
        conversa_id=row.conversa_id,
        mensagem_id=row.mensagem_id,
        usuario_id=row.usuario_id,
        origem=OrigemApontamento(row.origem),
        texto_original=row.texto_original,
        correcao=row.correcao,
        motivo=row.motivo,
        situacao=SituacaoApontamento(row.situacao),
        nota_equipe=row.nota_equipe,
        decidido_por=row.decidido_por,
        decidido_em=row.decidido_em,
        criado_em=row.criado_em,
        atualizado_em=row.atualizado_em,
    )


def _deslocamento(pagina: int, por_pagina: int) -> int:
    return (max(pagina, 1) - 1) * por_pagina


class RepositorioApontamentosSql:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def criar(self, novo: NovoApontamento) -> Apontamento:
        row = ApontamentoRow(
            loja_id=novo.loja_id,
            conversa_id=novo.conversa_id,
            mensagem_id=novo.mensagem_id,
            usuario_id=novo.usuario_id,
            origem=novo.origem.value,
            texto_original=novo.texto_original,
            correcao=novo.correcao,
            motivo=novo.motivo,
            situacao=_PENDENTE,
        )
        self._s.add(row)
        await self._s.flush()
        await self._s.refresh(row)
        return _apontamento(row)

    async def obter(self, loja_id: UUID, apontamento_id: UUID) -> Apontamento | None:
        row = await self._s.scalar(
            select(ApontamentoRow)
            .where(ApontamentoRow.id == apontamento_id, ApontamentoRow.loja_id == loja_id)
            .execution_options(populate_existing=True)
        )
        return None if row is None else _apontamento(row)

    async def obter_por_id(self, apontamento_id: UUID) -> Apontamento | None:
        row = await self._s.scalar(
            select(ApontamentoRow)
            .where(ApontamentoRow.id == apontamento_id)
            .execution_options(populate_existing=True)
        )
        return None if row is None else _apontamento(row)

    async def atualizar_se_pendente(
        self, loja_id: UUID, apontamento_id: UUID, correcao: str, motivo: str | None
    ) -> bool:
        resultado = await self._s.execute(
            update(ApontamentoRow)
            .where(
                ApontamentoRow.id == apontamento_id,
                ApontamentoRow.loja_id == loja_id,
                ApontamentoRow.situacao == _PENDENTE,
            )
            .values(correcao=correcao, motivo=motivo, atualizado_em=func.clock_timestamp())
            .execution_options(synchronize_session=False)
        )
        return bool(resultado.rowcount)  # type: ignore[attr-defined]

    async def apagar_se_pendente(self, loja_id: UUID, apontamento_id: UUID) -> bool:
        resultado = await self._s.execute(
            delete(ApontamentoRow)
            .where(
                ApontamentoRow.id == apontamento_id,
                ApontamentoRow.loja_id == loja_id,
                ApontamentoRow.situacao == _PENDENTE,
            )
            .execution_options(synchronize_session=False)
        )
        return bool(resultado.rowcount)  # type: ignore[attr-defined]

    async def decidir_se_pendente(
        self,
        apontamento_id: UUID,
        situacao: SituacaoApontamento,
        nota: str | None,
        decidido_por: UUID | None,
        decidido_em: datetime,
    ) -> bool:
        resultado = await self._s.execute(
            update(ApontamentoRow)
            .where(ApontamentoRow.id == apontamento_id, ApontamentoRow.situacao == _PENDENTE)
            .values(
                situacao=situacao.value,
                nota_equipe=nota,
                decidido_por=decidido_por,
                decidido_em=decidido_em,
                atualizado_em=func.clock_timestamp(),
            )
            .execution_options(synchronize_session=False)
        )
        return bool(resultado.rowcount)  # type: ignore[attr-defined]

    async def listar_da_loja(
        self,
        loja_id: UUID,
        *,
        situacao: SituacaoApontamento | None = None,
        conversa_id: UUID | None = None,
        pagina: int = 1,
        por_pagina: int = 20,
    ) -> PaginaApontamentos:
        filtros: list[ColumnElement[bool]] = [ApontamentoRow.loja_id == loja_id]
        if situacao is not None:
            filtros.append(ApontamentoRow.situacao == situacao.value)
        if conversa_id is not None:
            filtros.append(ApontamentoRow.conversa_id == conversa_id)
        total = await self._s.scalar(
            select(func.count()).select_from(ApontamentoRow).where(*filtros)
        )
        rows = await self._s.scalars(
            select(ApontamentoRow)
            .where(*filtros)
            .order_by(ApontamentoRow.criado_em.desc(), ApontamentoRow.id.desc())
            .limit(por_pagina)
            .offset(_deslocamento(pagina, por_pagina))
            .execution_options(populate_existing=True)
        )
        return PaginaApontamentos(itens=[_apontamento(r) for r in rows], total=int(total or 0))

    async def listar_fila(
        self,
        *,
        loja_id: UUID | None = None,
        situacao: SituacaoApontamento | None = None,
        pagina: int = 1,
        por_pagina: int = 20,
    ) -> PaginaFila:
        filtros: list[ColumnElement[bool]] = []
        if loja_id is not None:
            filtros.append(ApontamentoRow.loja_id == loja_id)
        if situacao is not None:
            filtros.append(ApontamentoRow.situacao == situacao.value)
        total = await self._s.scalar(
            select(func.count()).select_from(ApontamentoRow).where(*filtros)
        )
        linhas = await self._s.execute(
            select(ApontamentoRow, Loja.nome, Lead.nome)
            .join(Loja, Loja.id == ApontamentoRow.loja_id)
            .outerjoin(Conversa, Conversa.id == ApontamentoRow.conversa_id)
            .outerjoin(Lead, Lead.id == Conversa.lead_id)
            .where(*filtros)
            .order_by(ApontamentoRow.criado_em, ApontamentoRow.id)
            .limit(por_pagina)
            .offset(_deslocamento(pagina, por_pagina))
            .execution_options(populate_existing=True)
        )
        itens = [
            ApontamentoDaFila(
                apontamento=_apontamento(row),
                loja_nome=loja_nome,
                nomes_lead=(lead_nome,) if lead_nome else (),
            )
            for row, loja_nome, lead_nome in linhas.all()
        ]
        return PaginaFila(itens=itens, total=int(total or 0))

    async def contar_pendentes(self) -> int:
        total = await self._s.scalar(
            select(func.count())
            .select_from(ApontamentoRow)
            .where(ApontamentoRow.situacao == _PENDENTE)
        )
        return int(total or 0)
