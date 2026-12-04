"""Repositorio SQL do perfil de atendimento (porta em `application/perfil_atendimento`).

So `flush`/`execute`: quem comita e o chamador. JSONB com conversao explicita dos dataclasses
(enums como texto, conjuntos como lista ordenada), sem pickle.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.models import Loja, PerfilAtendimentoRow
from app.domain.perfil_atendimento import (
    ConversasAnonimizadas,
    Diferencial,
    NovaVersao,
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    SituacaoPerfil,
    TomPartida,
    UsoEmoji,
    VersaoPerfil,
    VozExtraida,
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
    }


def respostas_de_json(d: dict[str, Any]) -> RespostasAtendimento:
    return RespostasAtendimento(
        tom=TomPartida(d["tom"]),
        emoji=UsoEmoji(d["emoji"]),
        ritmo=Ritmo(d["ritmo"]),
        diferenciais=frozenset(Diferencial(x) for x in d.get("diferenciais") or []),
        diferenciais_extras=tuple(d.get("diferenciais_extras") or []),
        expressoes=tuple(d.get("expressoes") or []),
    )


def voz_para_json(v: VozExtraida | None) -> dict[str, Any] | None:
    if v is None:
        return None
    return {
        "cumprimento": v.cumprimento,
        "despedida": v.despedida,
        "expressoes": list(v.expressoes),
        "frases_exemplo": list(v.frases_exemplo),
        "tom_observado": v.tom_observado.value if v.tom_observado else None,
        "emoji_observado": v.emoji_observado.value if v.emoji_observado else None,
    }


def voz_de_json(d: dict[str, Any] | None) -> VozExtraida | None:
    if d is None:
        return None
    tom, emoji = d.get("tom_observado"), d.get("emoji_observado")
    return VozExtraida(
        cumprimento=d.get("cumprimento"),
        despedida=d.get("despedida"),
        expressoes=tuple(d.get("expressoes") or []),
        frases_exemplo=tuple(d.get("frases_exemplo") or []),
        tom_observado=TomPartida(tom) if tom else None,
        emoji_observado=UsoEmoji(emoji) if emoji else None,
    )


def conversas_para_json(c: ConversasAnonimizadas | None) -> list[Any] | None:
    if c is None:
        return None
    return [[[autor, texto] for autor, texto in conversa] for conversa in c]


def conversas_de_json(d: list[Any] | None) -> ConversasAnonimizadas | None:
    if d is None:
        return None
    return tuple(tuple((str(m[0]), str(m[1])) for m in conversa) for conversa in d)


def _versao(row: PerfilAtendimentoRow) -> VersaoPerfil:
    return VersaoPerfil(
        id=row.id,
        loja_id=row.loja_id,
        numero=row.numero,
        situacao=SituacaoPerfil(row.situacao),
        respostas=respostas_de_json(row.respostas),
        voz=voz_de_json(row.voz),
        divergencias=tuple(row.divergencias or []),
        conversas=conversas_de_json(row.conversas),
        motivo_recusa=row.motivo_recusa,
        teste=row.teste,
        criado_em=row.criado_em,
        decidido_em=row.decidido_em,
    )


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
            voz=voz_para_json(nova.voz),
            divergencias=list(nova.divergencias),
            conversas=conversas_para_json(nova.conversas),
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
        row.situacao = versao.situacao.value
        row.voz = voz_para_json(versao.voz)
        row.divergencias = list(versao.divergencias)
        row.conversas = conversas_para_json(versao.conversas)
        row.motivo_recusa = versao.motivo_recusa
        row.teste = versao.teste
        row.decidido_em = versao.decidido_em
        await self._s.flush()

    async def salvar_se_situacao(self, versao: VersaoPerfil, esperada: SituacaoPerfil) -> bool:
        # UPDATE condicional no banco: nao depende da linha em cache na sessao.
        resultado = await self._s.execute(
            update(PerfilAtendimentoRow)
            .where(
                PerfilAtendimentoRow.id == versao.id,
                PerfilAtendimentoRow.situacao == esperada.value,
            )
            .values(
                situacao=versao.situacao.value,
                voz=voz_para_json(versao.voz),
                divergencias=list(versao.divergencias),
                conversas=conversas_para_json(versao.conversas),
                motivo_recusa=versao.motivo_recusa,
                teste=versao.teste,
                decidido_em=versao.decidido_em,
            )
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
