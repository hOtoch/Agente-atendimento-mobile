"""Gravacao Postgres da analise de qualidade (spec 013, T3).

Cada metodo abre a PROPRIA sessao e faz commit (o cron roda no worker, fora de qualquer
requisicao). `gravar_dia` e uma transacao so: apaga o dia, regrava e registra em `qualidade_dias`;
a marca "nao e erro" das violacoes de mesma chave `(conversa_id, checagem, turno_indice)` sobrevive.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.models import (
    QualidadeConversaRow,
    QualidadeDiaRow,
    QualidadeViolacaoRow,
)
from app.application.qualidade.analisar import Trecho
from app.domain.qualidade.agregacao import mediana
from app.domain.qualidade.modelos import ResultadoConversa

_Chave = tuple[UUID, str, int | None]


class GravacaoQualidadeSql:
    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = factory

    async def mediana_custo(self, modelo: str, ate: date, dias: int, minimo: int) -> Decimal | None:
        async with self._factory() as session:
            custos = (
                (
                    await session.execute(
                        select(QualidadeConversaRow.custo_usd).where(
                            QualidadeConversaRow.modelo == modelo,
                            QualidadeConversaRow.custo_usd.is_not(None),
                            QualidadeConversaRow.dia >= ate - timedelta(days=dias),
                            QualidadeConversaRow.dia < ate,
                        )
                    )
                )
                .scalars()
                .all()
            )
        if len(custos) < minimo:
            return None
        return mediana([c for c in custos if c is not None])

    async def gravar_dia(
        self,
        dia: date,
        resultados: Sequence[ResultadoConversa],
        trechos: Mapping[tuple[UUID, int], Trecho],
    ) -> None:
        async with self._factory() as session:
            try:
                marcas = await self._marcas_do_dia(session, dia)
                await session.execute(
                    delete(QualidadeConversaRow).where(QualidadeConversaRow.dia == dia)
                )
                conversas: list[dict[str, Any]] = []
                violacoes: list[dict[str, Any]] = []
                for r in resultados:
                    c = r.conversa
                    resultado_id = uuid.uuid4()
                    conversas.append(
                        {
                            "id": resultado_id,
                            "dia": dia,
                            "loja_id": c.loja_id,
                            "lead_id": c.lead_id,
                            "conversa_id": c.conversa_id,
                            "modelo": r.modelo,
                            "custo_usd": r.custo_usd,
                            "custo_sem_base": r.custo_sem_base,
                        }
                    )
                    for v in r.violacoes:
                        trecho = trechos.get((c.conversa_id, v.turno_indice))
                        por, em = marcas.get(
                            (c.conversa_id, v.checagem, v.turno_indice), (None, None)
                        )
                        violacoes.append(
                            {
                                "id": uuid.uuid4(),
                                "resultado_id": resultado_id,
                                "metrica": v.metrica.value,
                                "checagem": v.checagem,
                                "turno_indice": v.turno_indice,
                                "motivo": v.motivo,
                                "trecho": None if trecho is None else trecho.para_dict(),
                                "nao_e_erro_por": por,
                                "nao_e_erro_em": em,
                            }
                        )
                if conversas:
                    await session.execute(insert(QualidadeConversaRow), conversas)
                if violacoes:
                    await session.execute(insert(QualidadeViolacaoRow), violacoes)
                registro = pg_insert(QualidadeDiaRow).values(dia=dia, conversas=len(resultados))
                await session.execute(
                    registro.on_conflict_do_update(
                        index_elements=[QualidadeDiaRow.dia],
                        set_={"analisado_em": func.now(), "conversas": registro.excluded.conversas},
                    )
                )
                await session.commit()
            except BaseException:
                await session.rollback()
                raise

    async def _marcas_do_dia(
        self, session: AsyncSession, dia: date
    ) -> dict[_Chave, tuple[UUID | None, datetime | None]]:
        linhas = await session.execute(
            select(
                QualidadeConversaRow.conversa_id,
                QualidadeViolacaoRow.checagem,
                QualidadeViolacaoRow.turno_indice,
                QualidadeViolacaoRow.nao_e_erro_por,
                QualidadeViolacaoRow.nao_e_erro_em,
            )
            .join(
                QualidadeConversaRow, QualidadeConversaRow.id == QualidadeViolacaoRow.resultado_id
            )
            .where(
                QualidadeConversaRow.dia == dia,
                QualidadeViolacaoRow.nao_e_erro_em.is_not(None),
            )
        )
        return {(conv, chk, tur): (por, em) for conv, chk, tur, por, em in linhas}

    async def apagar_anteriores_a(self, dia: date) -> int:
        async with self._factory() as session:
            apagadas = await session.execute(
                delete(QualidadeConversaRow).where(QualidadeConversaRow.dia < dia)
            )
            await session.execute(delete(QualidadeDiaRow).where(QualidadeDiaRow.dia < dia))
            await session.commit()
            return int(apagadas.rowcount or 0)  # type: ignore[attr-defined]
