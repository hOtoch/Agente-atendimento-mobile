"""Tipos da analise de qualidade (spec 013). Dominio puro: sem IO, sem relogio, sem LLM.

A fonte (adaptador) monta uma `ConversaAnalisada` a partir do rastro dos turnos; o dominio so
confere. Turnos com `do_dia=False` sao o historico: dao contexto (valores ja calculados, perguntas
anteriores) mas nunca geram violacao.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID


class Metrica(StrEnum):
    REGRAS = "regras"
    FERRAMENTA = "ferramenta"
    FALA_FIEL = "fala_fiel"
    EFICIENCIA = "eficiencia"
    # TOM = "tom" entra na M27 (juiz calibrado)


@dataclass(frozen=True)
class FerramentaTurno:
    nome: str
    entrada: Mapping[str, Any]
    saida: Mapping[str, Any]
    """Completa: a fonte resolve a truncagem do rastro."""
    erro: bool
    recusa: bool
    """RecusaDeNegocio (`saida["recusa"] is True`): a trava funcionando, nao e erro."""
    saida_disponivel: bool = True
    """False quando a saida truncada no rastro nao pode ser recuperada: a checagem de valor sem
    origem pula o turno (nao acusa) e a saida nao conta como origem de valor."""


@dataclass(frozen=True)
class TurnoAnalisado:
    indice: int
    """0..n na conversa (inclui o historico)."""
    criado_em: datetime
    do_dia: bool
    """False = historico (contexto), nao e avaliado."""
    entradas: tuple[str, ...]
    """Falas do cliente no turno (texto ou transcricao)."""
    ferramentas: tuple[FerramentaTurno, ...]
    respostas: tuple[str, ...]
    """Textos enviados pela IA no turno."""
    handoff_solicitado: bool
    acordo_fechado: bool
    """O diff de estado do turno ganhou `acordo`."""
    pedido_confirmado: bool
    """O diff de estado do turno ganhou `pedido_confirmado`."""
    custo_usd: Decimal | None
    modelo: str | None


@dataclass(frozen=True)
class ConversaAnalisada:
    loja_id: UUID
    lead_id: UUID
    conversa_id: UUID
    dia: date
    turnos: tuple[TurnoAnalisado, ...]
    teto_desconto: Decimal
    oportunidade_max: Decimal
    nomes_do_cliente: tuple[str, ...]
    """Para anonimizar o trecho (ficha + lead)."""


@dataclass(frozen=True)
class Violacao:
    metrica: Metrica
    checagem: str
    turno_indice: int
    motivo: str
    """Linguagem simples, sem dado pessoal."""


@dataclass(frozen=True)
class Limites:
    respostas_ate_o_preco: int = 2
    ferramentas_por_turno: int = 4
    repeticoes_loop: int = 2
    fator_custo: Decimal = Decimal(2)
    amostra_minima_custo: int = 20


@dataclass(frozen=True)
class ResultadoConversa:
    conversa: ConversaAnalisada
    violacoes: tuple[Violacao, ...]
    custo_usd: Decimal | None
    """Soma dos turnos do dia."""
    modelo: str | None
    """O mais usado nos turnos do dia."""
    custo_sem_base: bool
    """Mediana (ou custo) indisponivel: o custo nao foi avaliado."""
