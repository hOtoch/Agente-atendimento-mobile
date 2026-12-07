"""Consulta da qualidade da IA pela equipe (spec 013, T4): resumo, serie, violacoes e "nao e erro".

A porta `LeituraQualidade` entrega contagens ja agregadas (o SQL fica no adaptador); aqui o codigo
calcula os percentuais com o dominio (`ValorMetrica`), a variacao contra o periodo anterior de mesmo
tamanho e completa a serie com os dias sem analise. Violacao marcada "nao e erro" sai da conta
(a leitura ja a desconsidera ao contar as conversas aprovadas).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Protocol
from uuid import UUID

from app.application.config.modelos import ErroCampo, ErrosDeValidacao
from app.application.metricas import DIAS_PADRAO, LIMITE_DIAS
from app.domain.metricas import FUSO, Periodo
from app.domain.qualidade.agregacao import ValorMetrica
from app.domain.qualidade.modelos import Metrica

POR_PAGINA = 50
_UMA_CASA = Decimal("0.1")


class ViolacaoNaoEncontrada(Exception):
    def __init__(self, violacao_id: object) -> None:
        super().__init__(f"violacao nao encontrada: {violacao_id}")
        self.violacao_id = violacao_id


# --- o que a porta de leitura devolve ---------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ResumoBruto:
    """Conversas analisadas no periodo e, por metrica, quantas passaram (sem violacao valida)."""

    analisadas: int
    valores: Sequence[ValorMetrica]
    custo_sem_base: bool
    """Alguma conversa do periodo ficou sem mediana de custo (o custo nao foi avaliado nela)."""


@dataclass(frozen=True, slots=True)
class DiaQualidade:
    """Um dia analisado (`qualidade_dias`): dias nao analisados nao vem; o caso de uso completa."""

    dia: date
    analisadas: int
    valores: Sequence[ValorMetrica]


@dataclass(frozen=True, slots=True)
class MarcaNaoEErro:
    por_email: str | None
    """`None` quando quem marcou foi removido."""
    em: datetime


@dataclass(frozen=True, slots=True)
class ItemViolacao:
    id: UUID
    dia: date
    loja_id: UUID
    loja_nome: str
    metrica: Metrica
    checagem: str
    motivo: str
    nao_e_erro: MarcaNaoEErro | None


@dataclass(frozen=True, slots=True)
class TrechoViolacao:
    """Trecho anonimizado guardado com a violacao (formato do `Trecho` da analise diaria)."""

    cliente: tuple[str, ...] = ()
    resposta_anterior: str | None = None
    respostas: tuple[str, ...] = ()
    ferramentas: tuple[Mapping[str, Any], ...] = ()


@dataclass(frozen=True, slots=True)
class DetalheViolacao:
    item: ItemViolacao
    turno_indice: int | None
    trecho: TrechoViolacao | None


@dataclass(frozen=True, slots=True)
class FiltroViolacoes:
    de: date
    ate: date
    loja_id: UUID | None = None
    metrica: Metrica | None = None
    pagina: int = 1
    por_pagina: int = POR_PAGINA


@dataclass(frozen=True, slots=True)
class PaginaViolacoes:
    itens: Sequence[ItemViolacao]
    total: int


class LeituraQualidade(Protocol):
    async def resumo(self, de: date, ate: date, loja_id: UUID | None) -> ResumoBruto: ...

    async def serie(self, de: date, ate: date, loja_id: UUID | None) -> list[DiaQualidade]: ...

    async def violacoes(self, filtro: FiltroViolacoes) -> PaginaViolacoes: ...

    async def violacao(self, violacao_id: UUID) -> DetalheViolacao | None: ...

    async def marcar_nao_e_erro(self, violacao_id: UUID, usuario_id: UUID) -> bool:
        """`False` quando a violacao nao existe. Marcar de novo mantem a marca original."""
        ...

    async def desmarcar_nao_e_erro(self, violacao_id: UUID) -> bool:
        """`False` quando a violacao nao existe (desmarcar uma nao marcada e aceito)."""
        ...


# --- o que os casos de uso devolvem -----------------------------------------------------------


@dataclass(frozen=True, slots=True)
class IndicadorMetrica:
    metrica: Metrica
    percentual: Decimal | None
    aprovadas: int
    analisadas: int
    variacao: Decimal | None
    """Pontos percentuais contra o periodo anterior (1 casa); `None` se faltar um dos lados."""


@dataclass(frozen=True, slots=True)
class ResumoQualidade:
    periodo: Periodo
    analisadas: int
    metricas: tuple[IndicadorMetrica, ...]
    custo_sem_base: bool


@dataclass(frozen=True, slots=True)
class PontoDia:
    dia: date
    analisadas: int
    sem_analise: bool
    percentuais: Mapping[Metrica, Decimal | None]


def _hoje() -> date:
    return datetime.now(FUSO).date()


def _periodo(de: date | None, ate: date | None, hoje: Callable[[], date]) -> Periodo:
    fim = ate or hoje()
    inicio = de or fim - timedelta(days=DIAS_PADRAO - 1)
    if inicio > fim:
        raise ErrosDeValidacao([ErroCampo("de", "A data inicial não pode ser depois da final.")])
    if (fim - inicio).days + 1 > LIMITE_DIAS:
        raise ErrosDeValidacao(
            [ErroCampo("de", f"O período não pode passar de {LIMITE_DIAS} dias.")]
        )
    return Periodo(inicio, fim)


def _por_metrica(valores: Sequence[ValorMetrica]) -> dict[Metrica, ValorMetrica]:
    achados = {v.metrica: v for v in valores}
    return {m: achados.get(m, ValorMetrica(m, 0, 0)) for m in Metrica}


def _variacao(atual: Decimal | None, anterior: Decimal | None) -> Decimal | None:
    if atual is None or anterior is None:
        return None
    return (atual - anterior).quantize(_UMA_CASA)


class ConsultarQualidade:
    def __init__(self, leitura: LeituraQualidade, *, hoje: Callable[[], date] = _hoje) -> None:
        self._leitura = leitura
        self._hoje = hoje

    async def resumo(
        self, de: date | None, ate: date | None, loja_id: UUID | None
    ) -> ResumoQualidade:
        periodo = _periodo(de, ate, self._hoje)
        atual = await self._leitura.resumo(periodo.de, periodo.ate, loja_id)
        anterior_periodo = periodo.anterior()
        anterior = await self._leitura.resumo(anterior_periodo.de, anterior_periodo.ate, loja_id)
        a, b = _por_metrica(atual.valores), _por_metrica(anterior.valores)
        indicadores = tuple(
            IndicadorMetrica(
                metrica=m,
                percentual=a[m].percentual,
                aprovadas=a[m].aprovadas,
                analisadas=a[m].analisadas,
                variacao=_variacao(a[m].percentual, b[m].percentual),
            )
            for m in Metrica
        )
        return ResumoQualidade(periodo, atual.analisadas, indicadores, atual.custo_sem_base)

    async def serie(
        self, de: date | None, ate: date | None, loja_id: UUID | None
    ) -> list[PontoDia]:
        periodo = _periodo(de, ate, self._hoje)
        por_dia = {d.dia: d for d in await self._leitura.serie(periodo.de, periodo.ate, loja_id)}
        pontos: list[PontoDia] = []
        for dia in periodo.listar_dias():
            achado = por_dia.get(dia)
            if achado is None:
                pontos.append(PontoDia(dia, 0, True, dict.fromkeys(Metrica)))
                continue
            valores = _por_metrica(achado.valores)
            pontos.append(
                PontoDia(
                    dia,
                    achado.analisadas,
                    False,
                    {m: valores[m].percentual for m in Metrica},
                )
            )
        return pontos

    async def violacoes(
        self,
        de: date | None,
        ate: date | None,
        loja_id: UUID | None,
        metrica: Metrica | None,
        pagina: int,
    ) -> PaginaViolacoes:
        periodo = _periodo(de, ate, self._hoje)
        filtro = FiltroViolacoes(periodo.de, periodo.ate, loja_id, metrica, pagina, POR_PAGINA)
        return await self._leitura.violacoes(filtro)

    async def violacao(self, violacao_id: UUID) -> DetalheViolacao:
        achada = await self._leitura.violacao(violacao_id)
        if achada is None:
            raise ViolacaoNaoEncontrada(violacao_id)
        return achada


class MarcarNaoEErro:
    """A equipe diz que a violacao nao e erro (sai da conta) ou desfaz a marca."""

    def __init__(self, leitura: LeituraQualidade) -> None:
        self._leitura = leitura

    async def marcar(self, violacao_id: UUID, usuario_id: UUID) -> None:
        if not await self._leitura.marcar_nao_e_erro(violacao_id, usuario_id):
            raise ViolacaoNaoEncontrada(violacao_id)

    async def desfazer(self, violacao_id: UUID) -> None:
        if not await self._leitura.desmarcar_nao_e_erro(violacao_id):
            raise ViolacaoNaoEncontrada(violacao_id)
