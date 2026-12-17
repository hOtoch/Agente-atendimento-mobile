"""Repositorio Postgres do cadastro do ERP por loja (spec 042): regras, vistos e fila de pendentes.

Regras e itens vao em jsonb. A serializacao fica em funcoes puras (`*_para_json`/`*_de_json`),
com teste de ida e volta: `Dinheiro` vira texto decimal (sem perder centavo), `Capacidade` vira
int, enums viram o valor e conjuntos viram listas ordenadas (jsonb nao tem conjunto).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date, datetime, time
from decimal import Decimal
from types import MappingProxyType
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import and_, case, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.models import CadastroErpPendenteRow, CadastroErpRegrasRow
from app.domain.cadastro_erp import (
    CorrecaoItem,
    ImportadoVisto,
    ItemCadastro,
    ModeloDaLoja,
    MotivoPendencia,
    Pendente,
    PendenteGuardado,
    RegrasCadastroErp,
    StatusSugestao,
    SugestaoCadastro,
    TextoVisto,
    VistosErp,
)
from app.domain.estoque import Condicao
from app.domain.valores import Capacidade, Dinheiro

_FUSO = ZoneInfo("America/Sao_Paulo")

_STATUS_PARA_REPETIR = (StatusSugestao.TETO.value,)
_STATUS_QUE_GASTAM = (StatusSugestao.SUGERIDA, StatusSugestao.INVALIDA)


# --- serializacao jsonb (funcoes puras) ----------------------------------------------------------


def _dinheiro_para_json(d: Dinheiro | None) -> str | None:
    return None if d is None else str(d.valor)


def _dinheiro_de_json(v: str | None) -> Dinheiro | None:
    return None if v is None else Dinheiro.de(Decimal(v))


def _cap_para_json(c: Capacidade | None) -> int | None:
    return None if c is None else int(c)


def _cap_de_json(v: int | None) -> Capacidade | None:
    return None if v is None else Capacidade(v)


def _cond_de_json(v: str | None) -> Condicao | None:
    return None if v is None else Condicao(v)


def correcao_para_json(c: CorrecaoItem) -> dict[str, Any]:
    return {
        "modelo": c.modelo,
        "marca": c.marca,
        "capacidade": _cap_para_json(c.capacidade),
        "condicao": None if c.condicao is None else c.condicao.value,
        "cor": c.cor,
        "assinatura": c.assinatura,
    }


def correcao_de_json(d: Mapping[str, Any]) -> CorrecaoItem:
    return CorrecaoItem(
        modelo=d.get("modelo"),
        marca=d.get("marca"),
        capacidade=_cap_de_json(d.get("capacidade")),
        condicao=_cond_de_json(d.get("condicao")),
        cor=d.get("cor"),
        assinatura=d.get("assinatura"),
    )


def regras_para_json(r: RegrasCadastroErp) -> dict[str, Any]:
    return {
        "tipos_celular": sorted(r.tipos_celular),
        "tipos_fora": sorted(r.tipos_fora),
        "disponiveis": sorted(r.disponiveis),
        "indisponiveis": sorted(r.indisponiveis),
        "estados": {str(k): v.value for k, v in sorted(r.estados.items())},
        "capacidades": {str(k): int(v) for k, v in sorted(r.capacidades.items())},
        "modelos": {
            k: {"modelo": v.modelo, "marca": v.marca} for k, v in sorted(r.modelos.items())
        },
        "correcoes": {str(k): correcao_para_json(v) for k, v in sorted(r.correcoes.items())},
        "ignorados": sorted(r.ignorados),
        "nomes_ignorados": {str(k): v for k, v in sorted(r.nomes_ignorados.items())},
    }


def regras_de_json(d: Mapping[str, Any]) -> RegrasCadastroErp:
    return RegrasCadastroErp(
        tipos_celular=frozenset(d["tipos_celular"]),
        tipos_fora=frozenset(d["tipos_fora"]),
        disponiveis=frozenset(d["disponiveis"]),
        indisponiveis=frozenset(d["indisponiveis"]),
        estados=MappingProxyType({int(k): Condicao(v) for k, v in d["estados"].items()}),
        capacidades=MappingProxyType({int(k): Capacidade(v) for k, v in d["capacidades"].items()}),
        modelos=MappingProxyType(
            {k: ModeloDaLoja(modelo=v["modelo"], marca=v["marca"]) for k, v in d["modelos"].items()}
        ),
        correcoes=MappingProxyType(
            {int(k): correcao_de_json(v) for k, v in d["correcoes"].items()}
        ),
        ignorados=frozenset(int(x) for x in d["ignorados"]),
        # jsonb anterior a spec 049 nao tem o campo
        nomes_ignorados=MappingProxyType(
            {int(k): v for k, v in d.get("nomes_ignorados", {}).items()}
        ),
    )


def item_para_json(i: ItemCadastro) -> dict[str, Any]:
    return {
        "erp_produto_id": i.erp_produto_id,
        "sku": i.sku,
        "tipo": i.tipo,
        "acessorio": i.acessorio,
        "peca": i.peca,
        "servico": i.servico,
        "disponibilidade": i.disponibilidade,
        "quantidade": i.quantidade,
        "preco": _dinheiro_para_json(i.preco),
        "modelo_texto": i.modelo_texto,
        "descricao": i.descricao,
        "marca": i.marca,
        "estado_texto": i.estado_texto,
        "estado_id": i.estado_id,
        "capacidade_texto": i.capacidade_texto,
        "capacidade_id": i.capacidade_id,
        "cor_texto": i.cor_texto,
        "bateria_pct": i.bateria_pct,
        "tem_imei": i.tem_imei,
    }


def item_de_json(d: Mapping[str, Any]) -> ItemCadastro:
    return ItemCadastro(
        erp_produto_id=d["erp_produto_id"],
        sku=d["sku"],
        tipo=d["tipo"],
        acessorio=d["acessorio"],
        peca=d["peca"],
        servico=d["servico"],
        disponibilidade=d["disponibilidade"],
        quantidade=d["quantidade"],
        preco=_dinheiro_de_json(d["preco"]),
        modelo_texto=d["modelo_texto"],
        descricao=d["descricao"],
        marca=d["marca"],
        estado_texto=d["estado_texto"],
        estado_id=d["estado_id"],
        capacidade_texto=d["capacidade_texto"],
        capacidade_id=d["capacidade_id"],
        cor_texto=d["cor_texto"],
        bateria_pct=d["bateria_pct"],
        tem_imei=d["tem_imei"],
    )


def sugestao_para_json(s: SugestaoCadastro) -> dict[str, Any]:
    return {
        "modelo": s.modelo,
        "marca": s.marca,
        "capacidade": _cap_para_json(s.capacidade),
        "condicao": None if s.condicao is None else s.condicao.value,
        "cor": s.cor,
    }


def sugestao_de_json(d: Mapping[str, Any]) -> SugestaoCadastro:
    return SugestaoCadastro(
        modelo=d["modelo"],
        marca=d["marca"],
        capacidade=_cap_de_json(d["capacidade"]),
        condicao=_cond_de_json(d["condicao"]),
        cor=d["cor"],
    )


def _texto_visto_para_json(t: TextoVisto) -> dict[str, Any]:
    return {
        "texto": t.texto,
        "quantidade": t.quantidade,
        "parecem_celular": t.parecem_celular,
        "exemplos": list(t.exemplos),
    }


def _texto_visto_de_json(d: Mapping[str, Any]) -> TextoVisto:
    return TextoVisto(
        texto=d["texto"],
        quantidade=d["quantidade"],
        parecem_celular=d["parecem_celular"],
        exemplos=tuple(d["exemplos"]),
    )


def vistos_para_json(v: VistosErp) -> dict[str, Any]:
    return {
        "tipos": [_texto_visto_para_json(t) for t in v.tipos],
        "disponibilidades": [_texto_visto_para_json(t) for t in v.disponibilidades],
        "importados": {
            str(k): {"assinatura": i.assinatura, "chave_modelo": i.chave_modelo}
            for k, i in sorted(v.importados.items())
        },
    }


def vistos_de_json(d: Mapping[str, Any]) -> VistosErp:
    return VistosErp(
        tipos=tuple(_texto_visto_de_json(t) for t in d["tipos"]),
        disponibilidades=tuple(_texto_visto_de_json(t) for t in d["disponibilidades"]),
        # jsonb anterior a spec 049 nao tem o campo
        importados=MappingProxyType(
            {
                int(k): ImportadoVisto(assinatura=i["assinatura"], chave_modelo=i["chave_modelo"])
                for k, i in d.get("importados", {}).items()
            }
        ),
    )


def _para_guardado(row: CadastroErpPendenteRow) -> PendenteGuardado:
    return PendenteGuardado(
        pendente=Pendente(
            item=item_de_json(row.item),
            motivos=tuple(MotivoPendencia(m) for m in row.motivos),
            parcial=correcao_de_json(row.parcial),
            assinatura=row.assinatura,
        ),
        sugestao=None if row.sugestao is None else sugestao_de_json(row.sugestao),
        status_sugestao=None
        if row.status_sugestao is None
        else StatusSugestao(row.status_sugestao),
        criado_em=row.criado_em,
        sugerido_em=row.sugerido_em,
    )


def _dia_brasilia(em: datetime) -> date:
    return em.astimezone(_FUSO).date()


# --- repositorio ---------------------------------------------------------------------------------


class RepositorioCadastroErpSql:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def _garantir_linha(self, loja_id: UUID, em: datetime) -> None:
        """Cria a linha da loja com as regras padrao se ainda nao houver (nao mexe se houver)."""
        await self._s.execute(
            insert(CadastroErpRegrasRow)
            .values(
                loja_id=loja_id,
                regras=regras_para_json(RegrasCadastroErp.padrao()),
                atualizado_em=em,
            )
            .on_conflict_do_nothing(index_elements=[CadastroErpRegrasRow.loja_id])
        )

    async def obter_regras(self, loja_id: UUID) -> RegrasCadastroErp:
        regras = await self._s.scalar(
            select(CadastroErpRegrasRow.regras)
            .where(CadastroErpRegrasRow.loja_id == loja_id)
            .execution_options(populate_existing=True)
        )
        return RegrasCadastroErp.padrao() if regras is None else regras_de_json(regras)

    async def salvar_regras(
        self, loja_id: UUID, regras: RegrasCadastroErp, *, em: datetime
    ) -> None:
        bruto = regras_para_json(regras)
        stmt = insert(CadastroErpRegrasRow).values(loja_id=loja_id, regras=bruto, atualizado_em=em)
        await self._s.execute(
            stmt.on_conflict_do_update(
                index_elements=[CadastroErpRegrasRow.loja_id],
                set_={"regras": bruto, "atualizado_em": em},
            )
        )

    async def registrar_leitura(
        self, loja_id: UUID, pendentes: Sequence[Pendente], vistos: VistosErp, *, em: datetime
    ) -> None:
        await self._garantir_linha(loja_id, em)
        await self._s.execute(
            update(CadastroErpRegrasRow)
            .where(CadastroErpRegrasRow.loja_id == loja_id)
            .values(vistos=vistos_para_json(vistos), vistos_em=em)
        )
        novos = {p.item.erp_produto_id: p for p in pendentes}
        existentes = {
            r.erp_produto_id: r
            for r in (
                await self._s.execute(
                    select(CadastroErpPendenteRow)
                    .where(CadastroErpPendenteRow.loja_id == loja_id)
                    .execution_options(populate_existing=True)
                )
            ).scalars()
        }
        for erp_id, antiga in existentes.items():
            if erp_id not in novos:
                await self._s.delete(antiga)
        for erp_id, p in novos.items():
            campos = {
                "sku": p.item.sku,
                "assinatura": p.assinatura,
                "item": item_para_json(p.item),
                "motivos": [m.value for m in p.motivos],
                "parcial": correcao_para_json(p.parcial),
            }
            atual = existentes.get(erp_id)
            if atual is None:
                self._s.add(
                    CadastroErpPendenteRow(
                        loja_id=loja_id, erp_produto_id=erp_id, criado_em=em, **campos
                    )
                )
                continue
            if atual.assinatura != p.assinatura:  # o item mudou: a sugestao antiga nao vale mais
                atual.sugestao = None
                atual.status_sugestao = None
                atual.sugerido_em = None
            for nome, valor in campos.items():
                setattr(atual, nome, valor)
        await self._s.flush()

    async def obter_vistos(self, loja_id: UUID) -> VistosErp | None:
        bruto = await self._s.scalar(
            select(CadastroErpRegrasRow.vistos)
            .where(CadastroErpRegrasRow.loja_id == loja_id)
            .execution_options(populate_existing=True)
        )
        return None if bruto is None else vistos_de_json(bruto)

    async def listar_pendentes(self, loja_id: UUID) -> list[PendenteGuardado]:
        linhas = await self._s.execute(
            select(CadastroErpPendenteRow)
            .where(CadastroErpPendenteRow.loja_id == loja_id)
            .order_by(CadastroErpPendenteRow.criado_em, CadastroErpPendenteRow.erp_produto_id)
            .execution_options(populate_existing=True)
        )
        return [_para_guardado(r) for r in linhas.scalars()]

    async def obter_pendente(self, loja_id: UUID, erp_produto_id: int) -> PendenteGuardado | None:
        row = await self._s.scalar(
            select(CadastroErpPendenteRow)
            .where(
                CadastroErpPendenteRow.loja_id == loja_id,
                CadastroErpPendenteRow.erp_produto_id == erp_produto_id,
            )
            .execution_options(populate_existing=True)
        )
        return None if row is None else _para_guardado(row)

    async def remover_pendente(self, loja_id: UUID, erp_produto_id: int) -> bool:
        resultado = await self._s.execute(
            delete(CadastroErpPendenteRow)
            .where(
                CadastroErpPendenteRow.loja_id == loja_id,
                CadastroErpPendenteRow.erp_produto_id == erp_produto_id,
            )
            .returning(CadastroErpPendenteRow.id)
        )
        return resultado.first() is not None

    async def pendentes_para_sugerir(
        self, limite: int, *, hoje: date, teto: int
    ) -> list[tuple[UUID, PendenteGuardado]]:
        if limite <= 0:
            return []
        inicio_de_hoje = datetime.combine(hoje, time.min, tzinfo=_FUSO)
        loja_no_teto = (
            select(CadastroErpRegrasRow.loja_id)
            .where(
                CadastroErpRegrasRow.sugestoes_dia == hoje,
                CadastroErpRegrasRow.sugestoes_qtd >= teto,
            )
            .scalar_subquery()
        )
        linhas = await self._s.execute(
            select(CadastroErpPendenteRow)
            .where(
                or_(
                    CadastroErpPendenteRow.status_sugestao.is_(None),
                    CadastroErpPendenteRow.status_sugestao.in_(_STATUS_PARA_REPETIR),
                    and_(
                        CadastroErpPendenteRow.status_sugestao == StatusSugestao.ERRO.value,
                        CadastroErpPendenteRow.sugerido_em < inicio_de_hoje,
                    ),
                ),
                CadastroErpPendenteRow.loja_id.not_in(loja_no_teto),
            )
            .order_by(
                CadastroErpPendenteRow.criado_em,
                CadastroErpPendenteRow.loja_id,
                CadastroErpPendenteRow.erp_produto_id,
            )
            .limit(limite)
            .execution_options(populate_existing=True)
        )
        return [(r.loja_id, _para_guardado(r)) for r in linhas.scalars()]

    async def gravar_sugestao(
        self,
        loja_id: UUID,
        erp_produto_id: int,
        assinatura: str,
        sugestao: SugestaoCadastro | None,
        status: StatusSugestao,
        *,
        em: datetime,
    ) -> None:
        resultado = await self._s.execute(
            update(CadastroErpPendenteRow)
            .where(
                CadastroErpPendenteRow.loja_id == loja_id,
                CadastroErpPendenteRow.erp_produto_id == erp_produto_id,
                CadastroErpPendenteRow.assinatura == assinatura,
            )
            .values(
                sugestao=None if sugestao is None else sugestao_para_json(sugestao),
                status_sugestao=status.value,
                sugerido_em=em,
            )
            .returning(CadastroErpPendenteRow.id)
            .execution_options(synchronize_session=False)
        )
        if resultado.first() is None or status not in _STATUS_QUE_GASTAM:
            return
        dia = _dia_brasilia(em)
        await self._garantir_linha(loja_id, em)
        await self._s.execute(
            update(CadastroErpRegrasRow)
            .where(CadastroErpRegrasRow.loja_id == loja_id)
            .values(
                sugestoes_qtd=case(
                    (
                        CadastroErpRegrasRow.sugestoes_dia == dia,
                        CadastroErpRegrasRow.sugestoes_qtd + 1,
                    ),
                    else_=1,
                ),
                sugestoes_dia=dia,
            )
            .execution_options(synchronize_session=False)
        )

    async def sugestoes_no_dia(self, loja_id: UUID, dia: date) -> int:
        qtd = await self._s.scalar(
            select(CadastroErpRegrasRow.sugestoes_qtd)
            .where(
                CadastroErpRegrasRow.loja_id == loja_id, CadastroErpRegrasRow.sugestoes_dia == dia
            )
            .execution_options(populate_existing=True)
        )
        return qtd or 0

    async def pendente_mais_antigo(self, loja_id: UUID) -> datetime | None:
        return await self._s.scalar(
            select(func.min(CadastroErpPendenteRow.criado_em)).where(
                CadastroErpPendenteRow.loja_id == loja_id
            )
        )
