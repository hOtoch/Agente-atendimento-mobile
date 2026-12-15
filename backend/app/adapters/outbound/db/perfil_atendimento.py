"""Repositorio SQL do perfil de atendimento (porta em `application/perfil_atendimento`).

So `flush`/`execute`: quem comita e o chamador. JSONB com conversao explicita dos dataclasses
(enums como texto, conjuntos como lista ordenada), sem pickle. O banco nao guarda mais a leitura
de conversas (colunas `voz`, `conversas` e `divergencias` removidas na migration 0013).
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.models import Loja, Mensagem, PerfilAtendimentoRow, UsuarioRow
from app.application.perfil_atendimento.portas import MensagemNaoEncontrada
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


def _versao(row: PerfilAtendimentoRow, email: str | None = None) -> VersaoPerfil:
    return VersaoPerfil(
        id=row.id,
        loja_id=row.loja_id,
        numero=row.numero,
        situacao=SituacaoPerfil(row.situacao),
        respostas=respostas_de_json(row.respostas),
        motivo_recusa=row.motivo_recusa,
        criado_em=row.criado_em,
        decidido_em=row.decidido_em,
        aprovado_em=row.aprovado_em,
        enviado_por=row.enviado_por,
        aceite_em=row.aceite_em,
        aceite_texto=row.aceite_texto,
        enviado_por_email=email,
    )


def _campos(v: VersaoPerfil) -> dict[str, Any]:
    """As colunas que mudam depois da criacao (respostas e aceite nunca mudam)."""
    return {
        "situacao": v.situacao.value,
        "motivo_recusa": v.motivo_recusa,
        "decidido_em": v.decidido_em,
        "aprovado_em": v.aprovado_em,
    }


def _com_email() -> Any:
    """SELECT da versao junto com o e-mail de quem enviou (LEFT JOIN: o usuario pode ter sido
    apagado e `enviado_por` vira NULL)."""
    return select(PerfilAtendimentoRow, UsuarioRow.email).outerjoin(
        UsuarioRow, UsuarioRow.id == PerfilAtendimentoRow.enviado_por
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
            enviado_por=nova.enviado_por,
            aceite_em=nova.aceite_em,
            aceite_texto=nova.aceite_texto,
            aprovado_em=nova.aprovado_em,
            decidido_em=nova.aprovado_em,
        )
        self._s.add(row)
        await self._s.flush()
        await self._s.refresh(row, ["criado_em"])
        return await self._obter(row.id) or _versao(row)

    async def obter(self, versao_id: UUID) -> VersaoPerfil | None:
        return await self._obter(versao_id)

    async def _obter(self, versao_id: UUID) -> VersaoPerfil | None:
        # populate_existing: a linha pode estar velha no identity map (outra sessao mudou).
        linha = (
            await self._s.execute(
                _com_email()
                .where(PerfilAtendimentoRow.id == versao_id)
                .execution_options(populate_existing=True)
            )
        ).first()
        return None if linha is None else _versao(linha[0], linha[1])

    async def versoes(self, loja_id: UUID) -> list[VersaoPerfil]:
        linhas = await self._s.execute(
            _com_email()
            .where(PerfilAtendimentoRow.loja_id == loja_id)
            .order_by(PerfilAtendimentoRow.numero.desc())
            .execution_options(populate_existing=True)
        )
        return [_versao(row, email) for row, email in linhas]

    async def salvar(self, versao: VersaoPerfil) -> None:
        row = await self._s.get(PerfilAtendimentoRow, versao.id)
        if row is None:
            raise LookupError(f"Versao de perfil inexistente: {versao.id}")
        for coluna, valor in _campos(versao).items():
            setattr(row, coluna, valor)
        await self._s.flush()

    async def em_uso(self) -> list[tuple[UUID, VersaoPerfil]]:
        # A aprovada mais recente de cada loja (a que vale quando o perfil esta ligado).
        linhas = await self._s.execute(
            _com_email()
            .where(PerfilAtendimentoRow.situacao == SituacaoPerfil.APROVADO.value)
            .ext(distinct_on(PerfilAtendimentoRow.loja_id))
            .order_by(PerfilAtendimentoRow.loja_id, PerfilAtendimentoRow.numero.desc())
            .execution_options(populate_existing=True)
        )
        return [(row.loja_id, _versao(row, email)) for row, email in linhas]

    async def da_mensagem(self, mensagem_id: UUID) -> VersaoPerfil | None:
        achada = (
            await self._s.execute(
                select(Mensagem.id, Mensagem.perfil_versao_id).where(Mensagem.id == mensagem_id)
            )
        ).first()
        if achada is None:
            raise MensagemNaoEncontrada(f"Mensagem {mensagem_id} não encontrada")
        if achada.perfil_versao_id is None:
            return None
        return await self._obter(achada.perfil_versao_id)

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
        # So a aprovada mais recente interessa; `perfil_vigente` decide qual vale e leva o id da
        # versao junto (a consulta e a mesma do prompt: a prova nunca diverge do texto usado).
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
