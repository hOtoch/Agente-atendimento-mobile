"""Repositorio SQL do perfil de atendimento (porta em `application/perfil_atendimento`).

So `flush`/`execute`: quem comita e o chamador. JSONB com conversao explicita dos dataclasses
(enums como texto, conjuntos como lista ordenada), sem pickle. O banco nao guarda mais a leitura
de conversas: `VersaoPerfil.voz`, `divergencias` e `conversas` voltam vazios (o dominio os perde
na limpeza do M19).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.models import Loja, PerfilAtendimentoRow
from app.domain.perfil_atendimento import (
    Diferencial,
    NovaVersao,
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    SituacaoPerfil,
    TomPartida,
    UsoEmoji,
    VersaoPerfil,
    perfil_vigente,
)


def respostas_para_json(r: RespostasAtendimento) -> dict[str, Any]:
    return {
        "tom": r.tom.value,
        "emoji": r.emoji.value,
        "ritmo": r.ritmo.value,
        "diferenciais": sorted(d.value for d in r.diferenciais),
        "diferenciais_extras": list(r.diferenciais_extras),
        "expressoes": list(r.expressoes),
        "cumprimentos": list(r.cumprimentos),
        "despedidas": list(r.despedidas),
        "frases": list(r.frases),
        "rapport": r.rapport,
    }


def respostas_de_json(d: dict[str, Any]) -> RespostasAtendimento:
    return RespostasAtendimento(
        tom=TomPartida(d["tom"]),
        emoji=UsoEmoji(d["emoji"]),
        ritmo=Ritmo(d["ritmo"]),
        diferenciais=frozenset(Diferencial(x) for x in d.get("diferenciais") or []),
        diferenciais_extras=tuple(d.get("diferenciais_extras") or []),
        expressoes=tuple(d.get("expressoes") or []),
        cumprimentos=tuple(d.get("cumprimentos") or []),
        despedidas=tuple(d.get("despedidas") or []),
        frases=tuple(d.get("frases") or []),
        rapport=bool(d.get("rapport", True)),
    )


def _versao(row: PerfilAtendimentoRow) -> VersaoPerfil:
    return VersaoPerfil(
        id=row.id,
        loja_id=row.loja_id,
        numero=row.numero,
        situacao=SituacaoPerfil(row.situacao),
        respostas=respostas_de_json(row.respostas),
        voz=None,
        divergencias=(),
        conversas=None,
        motivo_recusa=row.motivo_recusa,
        teste=row.teste,
        criado_em=row.criado_em,
        decidido_em=row.decidido_em,
        tentativas_teste=row.tentativas_teste,
        conta_no_limite=row.conta_no_limite,
        aprovado_em=row.aprovado_em,
    )


def _campos(v: VersaoPerfil) -> dict[str, Any]:
    """As colunas que mudam depois da criacao."""
    return {
        "situacao": v.situacao.value,
        "motivo_recusa": v.motivo_recusa,
        "teste": v.teste,
        "decidido_em": v.decidido_em,
        "tentativas_teste": v.tentativas_teste,
        "conta_no_limite": v.conta_no_limite,
        "aprovado_em": v.aprovado_em,
    }


class RepositorioPerfisSql:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def travar_loja(self, loja_id: UUID) -> None:
        # Trava a linha da loja ate o fim da transacao: duas criacoes simultaneas nao pegam o
        # mesmo numero e o segundo envio so le as versoes anteriores depois do primeiro comitar.
        await self._s.execute(select(Loja.id).where(Loja.id == loja_id).with_for_update())

    async def criar_versao(self, loja_id: UUID, nova: NovaVersao) -> VersaoPerfil:
        await self.travar_loja(loja_id)
        ultimo = await self._s.scalar(
            select(func.max(PerfilAtendimentoRow.numero)).where(
                PerfilAtendimentoRow.loja_id == loja_id
            )
        )
        row = PerfilAtendimentoRow(
            loja_id=loja_id,
            numero=(ultimo or 0) + 1,
            situacao=nova.situacao.value,
            respostas=respostas_para_json(nova.respostas),
        )
        self._s.add(row)
        await self._s.flush()
        await self._s.refresh(row, ["criado_em"])
        return _versao(row)

    async def obter(self, versao_id: UUID) -> VersaoPerfil | None:
        # populate_existing: a linha pode estar velha no identity map (outra sessao mudou).
        row = await self._s.get(PerfilAtendimentoRow, versao_id, populate_existing=True)
        return None if row is None else _versao(row)

    async def versoes(self, loja_id: UUID) -> list[VersaoPerfil]:
        rows = await self._s.scalars(
            select(PerfilAtendimentoRow)
            .where(PerfilAtendimentoRow.loja_id == loja_id)
            .order_by(PerfilAtendimentoRow.numero.desc())
            .execution_options(populate_existing=True)
        )
        return [_versao(r) for r in rows]

    async def salvar(self, versao: VersaoPerfil) -> None:
        row = await self._s.get(PerfilAtendimentoRow, versao.id)
        if row is None:
            raise LookupError(f"Versao de perfil inexistente: {versao.id}")
        for coluna, valor in _campos(versao).items():
            setattr(row, coluna, valor)
        await self._s.flush()

    async def salvar_se_situacao(self, versao: VersaoPerfil, esperada: SituacaoPerfil) -> bool:
        # UPDATE condicional no banco: nao depende da linha em cache na sessao.
        resultado = await self._s.execute(
            update(PerfilAtendimentoRow)
            .where(
                PerfilAtendimentoRow.id == versao.id,
                PerfilAtendimentoRow.situacao == esperada.value,
            )
            .values(**_campos(versao))
            .execution_options(synchronize_session="fetch")
        )
        return bool(resultado.rowcount)  # type: ignore[attr-defined]

    async def em_revisao(self) -> list[tuple[UUID, VersaoPerfil]]:
        rows = await self._s.scalars(
            select(PerfilAtendimentoRow)
            .where(PerfilAtendimentoRow.situacao == SituacaoPerfil.EM_REVISAO.value)
            .order_by(PerfilAtendimentoRow.criado_em, PerfilAtendimentoRow.numero)
        )
        return [(r.loja_id, _versao(r)) for r in rows]

    async def em_teste_desde(self, antes: datetime) -> list[tuple[UUID, VersaoPerfil]]:
        # `decidido_em` de uma versao em teste e o fim da ultima tentativa (a repeticao).
        ultima = func.coalesce(PerfilAtendimentoRow.decidido_em, PerfilAtendimentoRow.criado_em)
        rows = await self._s.scalars(
            select(PerfilAtendimentoRow)
            .where(PerfilAtendimentoRow.situacao == SituacaoPerfil.EM_TESTE.value, ultima < antes)
            .order_by(PerfilAtendimentoRow.criado_em, PerfilAtendimentoRow.numero)
            .execution_options(populate_existing=True)
        )
        return [(r.loja_id, _versao(r)) for r in rows]

    async def definir_ativo(self, loja_id: UUID, ativo: bool) -> None:
        await self._s.execute(
            update(Loja).where(Loja.id == loja_id).values(perfil_atendimento_ativo=ativo)
        )

    async def ativo(self, loja_id: UUID) -> bool:
        valor = await self._s.scalar(
            select(Loja.perfil_atendimento_ativo).where(Loja.id == loja_id)
        )
        return True if valor is None else valor


class LeitorPerfilAtivoSql:
    """Implementa `LeitorPerfilAtivo` sobre uma sessao ja aberta (so leitura)."""

    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def perfil_ativo(self, loja_id: UUID) -> PerfilAtendimento | None:
        repo = RepositorioPerfisSql(self._s)
        if not await repo.ativo(loja_id):
            return None
        # So a aprovada mais recente interessa; `perfil_vigente` decide qual vale.
        row = await self._s.scalar(
            select(PerfilAtendimentoRow)
            .where(
                PerfilAtendimentoRow.loja_id == loja_id,
                PerfilAtendimentoRow.situacao == SituacaoPerfil.APROVADO.value,
            )
            .order_by(PerfilAtendimentoRow.numero.desc())
            .limit(1)
        )
        return perfil_vigente([] if row is None else [_versao(row)], True)


class LeitorPerfilAtivoPorFabrica:
    """Implementa `LeitorPerfilAtivo` abrindo uma sessao curta por chamada (API e worker)."""

    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = factory

    async def perfil_ativo(self, loja_id: UUID) -> PerfilAtendimento | None:
        async with self._factory() as session:
            return await LeitorPerfilAtivoSql(session).perfil_ativo(loja_id)
