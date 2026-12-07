"""Fonte Postgres da analise de qualidade (spec 013, T3): monta as `ConversaAnalisada` do dia.

Le o `rastro_turno` (um registro por turno da IA). Entram so conversas reais: loja
`situacao_agente='liberado'`, canal diferente de `webchat` (simulador) e telefone sem o prefixo
`demo:`. O dia vai de 00h a 24h de `America/Sao_Paulo`. Os turnos anteriores ao dia entram como
historico (`do_dia=False`); os posteriores ficam de fora.

A saida de uma ferramenta acima do limite do rastro vem truncada (`{"truncado", "previa"}`): a
fonte busca a completa na transcricao (`eventos.llm_mensagem`), pareando a chamada pelo nome, pela
entrada e pelo comeco da saida. Sem par, a saida fica `saida_disponivel=False` e a checagem de
valor sem origem pula o turno em vez de acusar.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Mapping
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.models import (
    Conversa,
    Ficha,
    Lead,
    Loja,
    RastroTurnoRow,
    RegrasPrecoRow,
)
from app.adapters.outbound.db.transcricao import RepositorioTranscricaoSql
from app.application.llm import ChamadaFerramenta, ResultadoFerramenta
from app.domain.qualidade.modelos import ConversaAnalisada, FerramentaTurno, TurnoAnalisado

FUSO = ZoneInfo("America/Sao_Paulo")
_VAZIO: tuple[Any, ...] = (None, "", False, [], {})


def janela_do_dia(dia: date) -> tuple[datetime, datetime]:
    """[00h, 24h) de `dia` em Brasilia, como instantes com fuso."""
    inicio = datetime.combine(dia, time.min, tzinfo=FUSO)
    return inicio, datetime.combine(dia + timedelta(days=1), time.min, tzinfo=FUSO)


def _cortado(valor: Any) -> bool:
    return isinstance(valor, dict) and valor.get("truncado") is True and "previa" in valor


class _Transcricao:
    """As ferramentas da transcricao (nome, entrada, saida completa), para achar o par de uma
    saida truncada no rastro."""

    def __init__(self, mensagens: list[Any]) -> None:
        pendentes: dict[str, tuple[str, dict[str, Any]]] = {}
        self._itens: list[tuple[str, dict[str, Any], str]] = []
        self._usados: set[int] = set()
        for mensagem in mensagens:
            for bloco in mensagem.blocos:
                if isinstance(bloco, ChamadaFerramenta):
                    pendentes[bloco.id] = (bloco.nome, bloco.entrada)
                elif isinstance(bloco, ResultadoFerramenta) and bloco.id_chamada in pendentes:
                    nome, entrada = pendentes[bloco.id_chamada]
                    self._itens.append((nome, entrada, bloco.conteudo))

    def achar(
        self, nome: str, entrada: Any, saida: Any
    ) -> tuple[dict[str, Any], dict[str, Any]] | None:
        for i, (nome_c, entrada_c, conteudo) in enumerate(self._itens):
            if i in self._usados or nome_c != nome:
                continue
            if _cortado(entrada):
                if not json.dumps(entrada_c, ensure_ascii=False).startswith(entrada["previa"]):
                    continue
            elif entrada_c != entrada:
                continue
            try:
                completa = json.loads(conteudo)
            except ValueError:
                continue
            if not isinstance(completa, dict):
                continue
            if _cortado(saida):
                if not conteudo.startswith(saida["previa"]):
                    continue
            elif completa != saida:
                continue
            self._usados.add(i)
            return entrada_c, completa
        return None


def _ganhou(estado: list[dict[str, Any]], campo: str) -> bool:
    """O diff de estado do turno trouxe `campo` (ou algum filho dele) saindo do vazio."""
    return any(
        (m.get("campo") == campo or str(m.get("campo", "")).startswith(f"{campo}."))
        and m.get("depois") not in _VAZIO
        and m.get("antes") in _VAZIO
        for m in estado
    )


def _decimal(valor: Any) -> Decimal | None:
    if valor is None:
        return None
    try:
        return Decimal(str(valor))
    except InvalidOperation:
        return None


def _modelo(chamadas: list[dict[str, Any]]) -> str | None:
    for c in chamadas:
        if c.get("modelo"):
            return str(c["modelo"])
    return None


class FonteConversasSql:
    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = factory

    async def conversas_do_dia(self, dia: date) -> list[ConversaAnalisada]:
        inicio, fim = janela_do_dia(dia)
        async with self._factory() as session:
            candidatas = (
                await session.execute(
                    select(Conversa.id, Conversa.loja_id, Conversa.lead_id, Lead.nome)
                    .join(Lead, Lead.id == Conversa.lead_id)
                    .join(Loja, Loja.id == Conversa.loja_id)
                    .where(
                        Loja.situacao_agente == "liberado",
                        Conversa.canal != "webchat",
                        Lead.canal != "webchat",
                        ~Lead.telefone.startswith("demo:"),
                        select(RastroTurnoRow.id)
                        .where(
                            RastroTurnoRow.conversa_id == Conversa.id,
                            RastroTurnoRow.criado_em >= inicio,
                            RastroTurnoRow.criado_em < fim,
                        )
                        .exists(),
                    )
                    .order_by(Conversa.criado_em, Conversa.id)
                )
            ).all()
            if not candidatas:
                return []
            conversa_ids = [c[0] for c in candidatas]
            rastros: dict[UUID, list[RastroTurnoRow]] = defaultdict(list)
            for r in (
                await session.execute(
                    select(RastroTurnoRow)
                    .where(
                        RastroTurnoRow.conversa_id.in_(conversa_ids), RastroTurnoRow.criado_em < fim
                    )
                    .order_by(
                        RastroTurnoRow.conversa_id, RastroTurnoRow.criado_em, RastroTurnoRow.rodada
                    )
                )
            ).scalars():
                rastros[r.conversa_id].append(r)
            regras_sql = await session.execute(
                select(
                    RegrasPrecoRow.loja_id,
                    RegrasPrecoRow.desconto_teto,
                    RegrasPrecoRow.oportunidade_valor,
                    RegrasPrecoRow.oportunidade_ativa,
                    RegrasPrecoRow.oportunidade_conta_no_teto,
                ).where(RegrasPrecoRow.loja_id.in_({c[1] for c in candidatas}))
            )
            regras = {
                loja_id: (teto, valor if ativa and not conta_no_teto else Decimal(0))
                for loja_id, teto, valor, ativa, conta_no_teto in regras_sql
            }
            fichas = await session.execute(
                select(Ficha.lead_id, Ficha.dados["nome_cliente"].astext)
                .where(Ficha.lead_id.in_({c[2] for c in candidatas}))
                .ext(distinct_on(Ficha.lead_id))
                .order_by(Ficha.lead_id, Ficha.versao.desc())
            )
            nomes_da_ficha = {lead_id: nome for lead_id, nome in fichas}
            conversas: list[ConversaAnalisada] = []
            for conversa_id, loja_id, lead_id, nome_lead in candidatas:
                teto, oportunidade = regras.get(loja_id, (Decimal(0), Decimal(0)))
                nomes = tuple(
                    dict.fromkeys(n for n in (nome_lead, nomes_da_ficha.get(lead_id)) if n)
                )
                conversas.append(
                    ConversaAnalisada(
                        loja_id=loja_id,
                        lead_id=lead_id,
                        conversa_id=conversa_id,
                        dia=dia,
                        turnos=await self._turnos(
                            session, conversa_id, rastros[conversa_id], inicio
                        ),
                        teto_desconto=teto,
                        oportunidade_max=oportunidade,
                        nomes_do_cliente=nomes,
                    )
                )
            return conversas

    async def _turnos(
        self,
        session: AsyncSession,
        conversa_id: UUID,
        linhas: list[RastroTurnoRow],
        inicio: datetime,
    ) -> tuple[TurnoAnalisado, ...]:
        transcricao: list[_Transcricao] = []  # carregada so se algum turno tiver saida truncada

        async def achar(
            nome: str, entrada: Any, saida: Any
        ) -> tuple[dict[str, Any], dict[str, Any]] | None:
            if not transcricao:
                mensagens = await RepositorioTranscricaoSql(session).listar(conversa_id)
                transcricao.append(_Transcricao(mensagens))
            return transcricao[0].achar(nome, entrada, saida)

        turnos: list[TurnoAnalisado] = []
        for indice, linha in enumerate(linhas):
            d = linha.dados
            ferramentas = [await _ferramenta(f, achar) for f in d.get("ferramentas") or []]
            estado = d.get("estado") or []
            enviou = int(d.get("saidas_enviadas") or 0) > 0 and bool(d.get("texto_final"))
            chamadas = d.get("chamadas_llm") or []
            turnos.append(
                TurnoAnalisado(
                    indice=indice,
                    criado_em=linha.criado_em,
                    do_dia=linha.criado_em >= inicio,
                    entradas=tuple(str(e) for e in d.get("entradas") or []),
                    ferramentas=tuple(ferramentas),
                    respostas=(str(d["texto_final"]),) if enviou else (),
                    handoff_solicitado=bool((d.get("handoff") or {}).get("solicitado")),
                    acordo_fechado=_ganhou(estado, "acordo"),
                    pedido_confirmado=_ganhou(estado, "pedido_confirmado"),
                    custo_usd=_decimal(d.get("custo_usd")),
                    modelo=_modelo(chamadas),
                )
            )
        return tuple(turnos)


async def _ferramenta(f: Mapping[str, Any], achar: Any) -> FerramentaTurno:
    nome = str(f.get("nome"))
    entrada, saida = f.get("entrada"), f.get("saida")
    erro = bool(f.get("erro"))
    disponivel = True
    if _cortado(entrada) or _cortado(saida):
        achada = await achar(nome, entrada, saida)
        if achada is not None:
            entrada, saida = achada
        elif _cortado(saida):
            saida, disponivel = {}, False
    entrada = entrada if isinstance(entrada, dict) else {}
    saida = saida if isinstance(saida, dict) else {}
    return FerramentaTurno(
        nome=nome,
        entrada=entrada,
        saida=saida,
        erro=erro,
        recusa=saida.get("recusa") is True,
        saida_disponivel=disponivel,
    )
