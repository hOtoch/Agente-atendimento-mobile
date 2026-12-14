"""Repositorio SQL da curadoria do eval (porta `RepositorioEval`, spec 036).

So `flush`/`execute`: quem comita e o chamador (a rota ou o job do worker). Os nomes de quem
disparou e de quem marcou vem do e-mail do login (o `usuarios` nao tem nome).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.models import (
    EvalDecisaoCasoRow,
    EvalItemRow,
    EvalMarcacaoRow,
    EvalRodadaRow,
    UsuarioRow,
)
from app.application.eval_curadoria import ItemEval, MarcacaoGravada, RodadaEval, RodadaRecusada
from app.domain.eval_curadoria import (
    AlvoMarcacao,
    CriterioRubrica,
    DecisaoCaso,
    Gravidade,
    Marcacao,
    SituacaoCaso,
    SituacaoRodada,
)

_EM_ANDAMENTO = (SituacaoRodada.NA_FILA.value, SituacaoRodada.RODANDO.value)
_INDICE_EM_ANDAMENTO = "uq_eval_rodadas_em_andamento"
_CAMPOS_RODADA = frozenset(
    {
        "situacao",
        "motivo",
        "modelos",
        "total_itens",
        "itens_concluidos",
        "aprovados",
        "custo_usd",
        "conta_no_limite",
        "avisos",
        "iniciada_em",
        "concluida_em",
    }
)


def _rodada(row: EvalRodadaRow, disparada_por_nome: str | None) -> RodadaEval:
    return RodadaEval(
        id=row.id,
        situacao=SituacaoRodada(row.situacao),
        motivo=row.motivo,
        disparada_por=row.disparada_por,
        modelos=dict(row.modelos),
        total_itens=row.total_itens,
        itens_concluidos=row.itens_concluidos,
        aprovados=row.aprovados,
        custo_usd=Decimal(row.custo_usd),
        conta_no_limite=row.conta_no_limite,
        avisos=tuple(row.avisos),
        criada_em=row.criada_em,
        iniciada_em=row.iniciada_em,
        concluida_em=row.concluida_em,
        disparada_por_nome=disparada_por_nome,
    )


def _item(row: EvalItemRow) -> ItemEval:
    return ItemEval(
        item_id=row.item_id,
        tipo=row.tipo,
        titulo=row.titulo,
        caso_hash=row.caso_hash,
        gravidade=row.gravidade,
        situacao=row.situacao,
        taxa=None if row.taxa is None else Decimal(row.taxa),
        caso=row.caso,
        tentativas=row.tentativas,
        aprovado=row.aprovado,
    )


def _decisao(row: EvalDecisaoCasoRow) -> DecisaoCaso:
    return DecisaoCaso(
        caso_id=row.caso_id,
        caso_hash=row.caso_hash,
        situacao=SituacaoCaso(row.situacao),
        gravidade=Gravidade(row.gravidade),
        rubrica=None
        if row.rubrica is None
        else tuple(CriterioRubrica(c["id"], c["descricao"]) for c in row.rubrica),
        comentario=row.comentario,
    )


def _valor_de_campo(nome: str, valor: Any) -> Any:
    if nome == "situacao":
        return SituacaoRodada(valor).value
    if nome == "avisos":
        return list(valor)
    if nome == "modelos":
        return dict(valor) if isinstance(valor, Mapping) else valor
    return valor


class RepositorioEvalSql:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    # --- rodadas ------------------------------------------------------------------------------

    def _selecao_rodadas(self) -> Any:
        return select(EvalRodadaRow, UsuarioRow.email).join(
            UsuarioRow, UsuarioRow.id == EvalRodadaRow.disparada_por, isouter=True
        )

    async def criar_rodada(self, disparada_por: UUID, total_itens: int | None) -> RodadaEval:
        row = EvalRodadaRow(
            situacao=SituacaoRodada.NA_FILA.value,
            disparada_por=disparada_por,
            total_itens=total_itens,
        )
        try:
            # savepoint: o conflito do indice nao pode derrubar a transacao da requisicao
            async with self._s.begin_nested():
                self._s.add(row)
                await self._s.flush()
        except IntegrityError as erro:
            if _INDICE_EM_ANDAMENTO in str(erro.orig):
                raise RodadaRecusada("em_andamento") from erro
            raise
        await self._s.refresh(row)
        nome = await self._s.scalar(select(UsuarioRow.email).where(UsuarioRow.id == disparada_por))
        return _rodada(row, nome)

    async def rodadas(self, limite: int = 30) -> list[RodadaEval]:
        linhas = await self._s.execute(
            self._selecao_rodadas().order_by(EvalRodadaRow.criada_em.desc()).limit(limite)
        )
        return [_rodada(r, nome) for r, nome in linhas.all()]

    async def rodadas_desde(self, inicio: datetime) -> list[RodadaEval]:
        linhas = await self._s.execute(
            self._selecao_rodadas()
            .where(EvalRodadaRow.criada_em >= inicio)
            .order_by(EvalRodadaRow.criada_em.desc())
        )
        return [_rodada(r, nome) for r, nome in linhas.all()]

    async def em_andamento(self) -> bool:
        achada = await self._s.scalar(
            select(EvalRodadaRow.id).where(EvalRodadaRow.situacao.in_(_EM_ANDAMENTO)).limit(1)
        )
        return achada is not None

    async def atualizar_rodada(self, rodada_id: UUID, **campos: Any) -> None:
        desconhecidos = set(campos) - _CAMPOS_RODADA
        if desconhecidos:
            raise ValueError(f"campos desconhecidos da rodada: {sorted(desconhecidos)}")
        if not campos:
            return
        valores = {k: _valor_de_campo(k, v) for k, v in campos.items()}
        await self._s.execute(
            update(EvalRodadaRow).where(EvalRodadaRow.id == rodada_id).values(**valores)
        )

    async def rodada(self, rodada_id: UUID) -> RodadaEval | None:
        linha = (
            await self._s.execute(
                self._selecao_rodadas()
                .where(EvalRodadaRow.id == rodada_id)
                .execution_options(populate_existing=True)
            )
        ).first()
        return None if linha is None else _rodada(linha[0], linha[1])

    async def ultima_rodada_concluida(self) -> RodadaEval | None:
        linha = (
            await self._s.execute(
                self._selecao_rodadas()
                .where(
                    EvalRodadaRow.situacao.in_(
                        (SituacaoRodada.CONCLUIDA.value, SituacaoRodada.PARCIAL.value)
                    )
                )
                .order_by(
                    EvalRodadaRow.concluida_em.desc().nulls_last(), EvalRodadaRow.criada_em.desc()
                )
                .limit(1)
            )
        ).first()
        return None if linha is None else _rodada(linha[0], linha[1])

    # --- itens --------------------------------------------------------------------------------

    async def gravar_item(self, rodada_id: UUID, item: ItemEval) -> None:
        valores = {
            "rodada_id": rodada_id,
            "item_id": item.item_id,
            "tipo": item.tipo,
            "titulo": item.titulo,
            "caso_hash": item.caso_hash,
            "gravidade": item.gravidade,
            "situacao": item.situacao,
            "taxa": item.taxa,
            "aprovado": item.aprovado,
            "caso": item.caso,
            "tentativas": item.tentativas,
        }
        comando = insert(EvalItemRow).values(**valores)
        atualizar = {k: v for k, v in valores.items() if k not in ("rodada_id", "item_id")}
        await self._s.execute(
            comando.on_conflict_do_update(
                index_elements=[EvalItemRow.rodada_id, EvalItemRow.item_id], set_=atualizar
            )
        )

    async def itens(self, rodada_id: UUID) -> list[ItemEval]:
        linhas = await self._s.scalars(
            select(EvalItemRow)
            .where(EvalItemRow.rodada_id == rodada_id)
            .order_by(EvalItemRow.item_id)
        )
        return [_item(r) for r in linhas]

    async def item(self, rodada_id: UUID, item_id: str) -> ItemEval | None:
        row = await self._s.scalar(
            select(EvalItemRow).where(
                EvalItemRow.rodada_id == rodada_id, EvalItemRow.item_id == item_id
            )
        )
        return None if row is None else _item(row)

    # --- marcacoes ----------------------------------------------------------------------------

    async def marcacoes(self, rodada_id: UUID) -> list[MarcacaoGravada]:
        linhas = await self._s.execute(
            select(EvalMarcacaoRow, UsuarioRow.email)
            .join(UsuarioRow, UsuarioRow.id == EvalMarcacaoRow.admin_id, isouter=True)
            .where(EvalMarcacaoRow.rodada_id == rodada_id)
            .order_by(
                EvalMarcacaoRow.item_id,
                EvalMarcacaoRow.tentativa,
                EvalMarcacaoRow.alvo,
                EvalMarcacaoRow.alvo_id,
            )
        )
        return [
            MarcacaoGravada(
                marcacao=Marcacao(
                    item_id=m.item_id,
                    tentativa=m.tentativa,
                    alvo=AlvoMarcacao(m.alvo),
                    alvo_id=m.alvo_id,
                    concorda=m.concorda,
                    comentario=m.comentario,
                ),
                admin_id=m.admin_id,
                admin_nome=email,
                marcada_em=m.marcada_em,
            )
            for m, email in linhas.all()
        ]

    async def gravar_marcacoes(
        self, rodada_id: UUID, marcacoes: Sequence[Marcacao], admin_id: UUID
    ) -> None:
        # no mesmo PUT o mesmo alvo pode vir duas vezes: vale a ultima (o upsert nao aceita
        # duas linhas iguais no mesmo comando)
        ultimas = {(m.item_id, m.tentativa, m.alvo, m.alvo_id): m for m in marcacoes}
        for m in ultimas.values():
            comando = insert(EvalMarcacaoRow).values(
                rodada_id=rodada_id,
                item_id=m.item_id,
                tentativa=m.tentativa,
                alvo=m.alvo.value,
                alvo_id=m.alvo_id,
                concorda=m.concorda,
                comentario=m.comentario,
                admin_id=admin_id,
            )
            await self._s.execute(
                comando.on_conflict_do_update(
                    constraint="rodada_item_alvo",
                    set_={
                        "concorda": comando.excluded.concorda,
                        "comentario": comando.excluded.comentario,
                        "admin_id": comando.excluded.admin_id,
                        "marcada_em": func.now(),
                    },
                )
            )

    # --- decisoes -----------------------------------------------------------------------------

    async def decisoes(self) -> dict[str, DecisaoCaso]:
        linhas = await self._s.scalars(select(EvalDecisaoCasoRow))
        return {r.caso_id: _decisao(r) for r in linhas}

    async def gravar_decisao(self, decisao: DecisaoCaso, admin_id: UUID) -> None:
        valores = {
            "caso_id": decisao.caso_id,
            "caso_hash": decisao.caso_hash,
            "situacao": decisao.situacao.value,
            "gravidade": decisao.gravidade.value,
            "rubrica": None
            if decisao.rubrica is None
            else [{"id": c.id, "descricao": c.descricao} for c in decisao.rubrica],
            "comentario": decisao.comentario,
            "admin_id": admin_id,
        }
        comando = insert(EvalDecisaoCasoRow).values(**valores)
        await self._s.execute(
            comando.on_conflict_do_update(
                index_elements=[EvalDecisaoCasoRow.caso_id],
                set_={
                    **{k: v for k, v in valores.items() if k != "caso_id"},
                    "atualizada_em": func.now(),
                },
            )
        )
