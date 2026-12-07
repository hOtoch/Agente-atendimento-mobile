"""Consulta da qualidade da IA (spec 013, T4): SQL sobre as tabelas da migration 0016.

Uma conversa passa numa metrica quando nao tem violacao valida dela; violacao marcada "nao e
erro" (`nao_e_erro_em` preenchido) fica fora da conta mas continua na lista.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.qualidade.consultar import (
    DetalheViolacao,
    DiaQualidade,
    FiltroViolacoes,
    ItemViolacao,
    MarcaNaoEErro,
    PaginaViolacoes,
    ResumoBruto,
    TrechoViolacao,
)
from app.domain.qualidade.agregacao import ValorMetrica
from app.domain.qualidade.modelos import Metrica

_APROVADAS = ",\n  ".join(
    f"count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM qualidade_violacoes v "
    f"WHERE v.resultado_id = c.id AND v.metrica = '{m.value}' AND v.nao_e_erro_em IS NULL)) "
    f"AS {m.value}"
    for m in Metrica
)
_LOJA = "AND (CAST(:loja AS uuid) IS NULL OR c.loja_id = :loja)"

_SQL_RESUMO = f"""
SELECT count(*) AS analisadas, coalesce(bool_or(c.custo_sem_base), false) AS custo_sem_base,
  {_APROVADAS}
FROM qualidade_conversas c
WHERE c.dia BETWEEN :de AND :ate {_LOJA}
"""

_SQL_SERIE = f"""
SELECT c.dia, count(*) AS analisadas, {_APROVADAS}
FROM qualidade_conversas c
WHERE c.dia BETWEEN :de AND :ate {_LOJA}
GROUP BY c.dia
"""

_SQL_DIAS_ANALISADOS = "SELECT dia FROM qualidade_dias WHERE dia BETWEEN :de AND :ate"

_JUNCOES_ITEM = """
FROM qualidade_violacoes v
JOIN qualidade_conversas c ON c.id = v.resultado_id
JOIN lojas l ON l.id = c.loja_id
LEFT JOIN usuarios u ON u.id = v.nao_e_erro_por
"""

_CAMPOS_ITEM = """
v.id, c.dia, c.loja_id, l.nome AS loja_nome, v.metrica, v.checagem, v.motivo,
v.nao_e_erro_em, u.email AS nao_e_erro_email
"""

_SQL_LISTA = f"""
SELECT {_CAMPOS_ITEM}
{_JUNCOES_ITEM}
WHERE c.dia BETWEEN :de AND :ate {_LOJA}
  AND (CAST(:metrica AS text) IS NULL OR v.metrica = :metrica)
ORDER BY c.dia DESC, c.analisado_em DESC, v.turno_indice DESC NULLS LAST, v.id
LIMIT :limite OFFSET :deslocamento
"""

_SQL_TOTAL = f"""
SELECT count(*)
{_JUNCOES_ITEM}
WHERE c.dia BETWEEN :de AND :ate {_LOJA}
  AND (CAST(:metrica AS text) IS NULL OR v.metrica = :metrica)
"""

_SQL_DETALHE = f"""
SELECT {_CAMPOS_ITEM}, v.turno_indice, v.trecho
{_JUNCOES_ITEM}
WHERE v.id = :id
"""


def _valores(linha: RowMapping) -> list[ValorMetrica]:
    return [ValorMetrica(m, int(linha[m.value]), int(linha["analisadas"])) for m in Metrica]


def _item(linha: RowMapping) -> ItemViolacao:
    marca = (
        None
        if linha["nao_e_erro_em"] is None
        else MarcaNaoEErro(linha["nao_e_erro_email"], linha["nao_e_erro_em"])
    )
    return ItemViolacao(
        id=linha["id"],
        dia=linha["dia"],
        loja_id=linha["loja_id"],
        loja_nome=linha["loja_nome"],
        metrica=Metrica(linha["metrica"]),
        checagem=linha["checagem"],
        motivo=linha["motivo"],
        nao_e_erro=marca,
    )


def _textos(valor: object) -> tuple[str, ...]:
    if not isinstance(valor, list):
        return ()
    return tuple(str(x) for x in valor)


def _trecho(bruto: object) -> TrechoViolacao | None:
    """Le o JSON guardado pela analise diaria, tolerante a campos ausentes."""
    if not isinstance(bruto, dict):
        return None
    anterior = bruto.get("resposta_anterior")
    ferramentas = bruto.get("ferramentas")
    return TrechoViolacao(
        cliente=_textos(bruto.get("cliente")),
        resposta_anterior=None if anterior is None else str(anterior),
        respostas=_textos(bruto.get("respostas")),
        ferramentas=tuple(f for f in ferramentas if isinstance(f, dict))
        if isinstance(ferramentas, list)
        else (),
    )


class LeituraQualidadeSql:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def resumo(self, de: date, ate: date, loja_id: UUID | None) -> ResumoBruto:
        linha = (
            (await self._s.execute(text(_SQL_RESUMO), {"de": de, "ate": ate, "loja": loja_id}))
            .mappings()
            .one()
        )
        return ResumoBruto(int(linha["analisadas"]), _valores(linha), bool(linha["custo_sem_base"]))

    async def serie(self, de: date, ate: date, loja_id: UUID | None) -> list[DiaQualidade]:
        parametros = {"de": de, "ate": ate}
        por_dia = {
            linha["dia"]: linha
            for linha in (
                await self._s.execute(text(_SQL_SERIE), {**parametros, "loja": loja_id})
            ).mappings()
        }
        dias: set[date] = set(por_dia)
        dias.update((await self._s.execute(text(_SQL_DIAS_ANALISADOS), parametros)).scalars())
        resultado: list[DiaQualidade] = []
        for dia in sorted(dias):
            linha = por_dia.get(dia)
            if linha is None:
                resultado.append(DiaQualidade(dia, 0, [ValorMetrica(m, 0, 0) for m in Metrica]))
            else:
                resultado.append(DiaQualidade(dia, int(linha["analisadas"]), _valores(linha)))
        return resultado

    async def violacoes(self, filtro: FiltroViolacoes) -> PaginaViolacoes:
        base: dict[str, Any] = {
            "de": filtro.de,
            "ate": filtro.ate,
            "loja": filtro.loja_id,
            "metrica": None if filtro.metrica is None else filtro.metrica.value,
        }
        total = int((await self._s.execute(text(_SQL_TOTAL), base)).scalar_one())
        linhas = (
            await self._s.execute(
                text(_SQL_LISTA),
                {
                    **base,
                    "limite": filtro.por_pagina,
                    "deslocamento": (max(filtro.pagina, 1) - 1) * filtro.por_pagina,
                },
            )
        ).mappings()
        itens: Sequence[ItemViolacao] = tuple(_item(linha) for linha in linhas)
        return PaginaViolacoes(itens, total)

    async def violacao(self, violacao_id: UUID) -> DetalheViolacao | None:
        linha = (await self._s.execute(text(_SQL_DETALHE), {"id": violacao_id})).mappings().first()
        if linha is None:
            return None
        return DetalheViolacao(_item(linha), linha["turno_indice"], _trecho(linha["trecho"]))

    async def _existe(self, violacao_id: UUID) -> bool:
        achada = await self._s.execute(
            text("SELECT 1 FROM qualidade_violacoes WHERE id = :id"), {"id": violacao_id}
        )
        return achada.first() is not None

    async def marcar_nao_e_erro(self, violacao_id: UUID, usuario_id: UUID) -> bool:
        if not await self._existe(violacao_id):
            return False
        await self._s.execute(
            text(
                "UPDATE qualidade_violacoes SET nao_e_erro_por = :usuario, nao_e_erro_em = :agora "
                "WHERE id = :id AND nao_e_erro_em IS NULL"
            ),
            {"id": violacao_id, "usuario": usuario_id, "agora": datetime.now(UTC)},
        )
        return True

    async def desmarcar_nao_e_erro(self, violacao_id: UUID) -> bool:
        if not await self._existe(violacao_id):
            return False
        await self._s.execute(
            text(
                "UPDATE qualidade_violacoes SET nao_e_erro_por = NULL, nao_e_erro_em = NULL "
                "WHERE id = :id"
            ),
            {"id": violacao_id},
        )
        return True
