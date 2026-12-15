"""Repositorios SQL do onboarding e da situacao do agente (portas em `application/onboarding`)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.models import Loja, OnboardingLojaRow, UsuarioRow
from app.application.onboarding.portas import ResumoLoja, SituacaoAtual
from app.domain.onboarding import (
    Aba,
    CanalAtendimento,
    Condicao,
    Erp,
    FaixaAtendimentos,
    FaixaTicket,
    FaixaVendedores,
    Marca,
    Objetivo,
    RespostasNegocio,
    SituacaoAgente,
)


def _valor(v: Any) -> Any:
    """Enums viram string e conjuntos viram lista ordenada (JSONB estavel)."""
    if isinstance(v, frozenset):
        return sorted(str(x) for x in v)
    return None if v is None else str(v) if not isinstance(v, bool | int) else v


def respostas_para_json(r: RespostasNegocio) -> dict[str, Any]:
    return {
        "atendimentos_mes": _valor(r.atendimentos_mes),
        "vendedores": _valor(r.vendedores),
        "condicao": _valor(r.condicao),
        "marcas": _valor(r.marcas),
        "aceita_troca": r.aceita_troca,
        "ticket_medio": _valor(r.ticket_medio),
        "erp": _valor(r.erp),
        "erp_outro": r.erp_outro,
        "canais": _valor(r.canais),
        "objetivos": _valor(r.objetivos),
        "desafio": r.desafio,
    }


def respostas_de_json(d: dict[str, Any]) -> RespostasNegocio:
    def um(enum: type, chave: str) -> Any:
        bruto = d.get(chave)
        return None if bruto is None else enum(bruto)

    def varios(enum: type, chave: str) -> frozenset[Any]:
        return frozenset(enum(x) for x in d.get(chave) or [])

    return RespostasNegocio(
        atendimentos_mes=um(FaixaAtendimentos, "atendimentos_mes"),
        vendedores=um(FaixaVendedores, "vendedores"),
        condicao=um(Condicao, "condicao"),
        marcas=varios(Marca, "marcas"),
        aceita_troca=d.get("aceita_troca"),
        ticket_medio=um(FaixaTicket, "ticket_medio"),
        erp=um(Erp, "erp"),
        erp_outro=d.get("erp_outro"),
        canais=varios(CanalAtendimento, "canais"),
        objetivos=varios(Objetivo, "objetivos"),
        desafio=d.get("desafio"),
    )


class RepositorioOnboardingSql:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def obter(self, loja_id: UUID) -> tuple[RespostasNegocio, frozenset[Aba]]:
        linha = await self._s.get(OnboardingLojaRow, loja_id, populate_existing=True)
        if linha is None:
            return RespostasNegocio(), frozenset()
        return respostas_de_json(linha.respostas_negocio), frozenset(
            Aba(a) for a in linha.abas_adiadas
        )

    async def _gravar(self, loja_id: UUID, **valores: Any) -> None:
        # upsert: a primeira gravacao cria a linha; as seguintes mexem so na coluna enviada
        agora = func.now()
        await self._s.execute(
            insert(OnboardingLojaRow)
            .values(loja_id=loja_id, atualizado_em=agora, **valores)
            .on_conflict_do_update(
                index_elements=[OnboardingLojaRow.loja_id],
                set_={**valores, "atualizado_em": agora},
            )
        )

    async def salvar_negocio(self, loja_id: UUID, r: RespostasNegocio) -> None:
        await self._gravar(loja_id, respostas_negocio=respostas_para_json(r))

    async def salvar_adiadas(self, loja_id: UUID, abas: frozenset[Aba]) -> None:
        await self._gravar(loja_id, abas_adiadas=sorted(str(a) for a in abas))


class SituacaoLojasSql:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def obter(self, loja_id: UUID) -> SituacaoAtual | None:
        achado = (
            await self._s.execute(
                select(Loja.situacao_agente, Loja.onboarding_enviado_em, Loja.ia_pausada).where(
                    Loja.id == loja_id
                )
            )
        ).first()
        return (
            None
            if achado is None
            else SituacaoAtual(SituacaoAgente(achado[0]), achado[1], achado[2])
        )

    async def definir_pausa(self, loja_id: UUID, pausada: bool) -> None:
        await self._s.execute(update(Loja).where(Loja.id == loja_id).values(ia_pausada=pausada))

    async def definir(
        self, loja_id: UUID, situacao: SituacaoAgente, *, enviado_em: datetime | None = None
    ) -> None:
        valores: dict[str, Any] = {"situacao_agente": str(situacao)}
        if enviado_em is not None:  # None preserva a data ja gravada
            valores["onboarding_enviado_em"] = enviado_em
        await self._s.execute(update(Loja).where(Loja.id == loja_id).values(**valores))

    async def listar(self) -> list[ResumoLoja]:
        # um dono por loja na pratica; havendo mais de um, vale o primeiro e-mail (ordem alfabetica)
        email_dono = (
            select(func.min(UsuarioRow.email))
            .where(UsuarioRow.loja_id == Loja.id)
            .correlate(Loja)
            .scalar_subquery()
        )
        linhas = await self._s.execute(
            select(
                Loja.id,
                Loja.nome,
                email_dono,
                Loja.situacao_agente,
                Loja.onboarding_enviado_em,
                Loja.ia_pausada,
            ).order_by(Loja.nome, Loja.id)
        )
        return [
            ResumoLoja(id_, nome, email, SituacaoAgente(situacao), enviado, pausada)
            for id_, nome, email, situacao, enviado, pausada in linhas.all()
        ]

    async def por_email(self, email: str) -> UUID | None:
        return (
            await self._s.execute(
                select(UsuarioRow.loja_id).where(UsuarioRow.email == email.strip().lower())
            )
        ).scalar_one_or_none()
