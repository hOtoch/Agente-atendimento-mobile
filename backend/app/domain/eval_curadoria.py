"""Regras puras da curadoria do eval (spec 036): concordancia juiz x admin, golden pronto e limite.

O admin geral marca Concordo/Discordo em cada criterio do juiz e em cada checagem de codigo das
tentativas de uma rodada do eval de passo e decide o destino de cada caso (aprovado, ajustar ou
arquivar). Tudo aqui e funcao pura, sem IO: o banco, a fila e o executor ficam na aplicacao.

- `concordancia`: so criterios do juiz entram (checagem de codigo e deterministica, nao e o juiz);
- `situacao_curadoria`: a decisao so vale enquanto o conteudo do caso (o hash) for o mesmo;
- `golden_pronto`: casos nao arquivados aprovados, revisados na rodada, com concordancia >= 90%;
- `pode_rodar`: uma rodada por vez e no maximo 3 por dia (dia de Brasilia), sem contar a que falhou
  antes de gastar.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, time
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Literal

from app.domain.metricas import FUSO

LIMITE_RODADAS_DIA = 3
CONCORDANCIA_MINIMA = Decimal("0.90")
TETO_RODADA_US = Decimal("1.00")

TIPO_CASO = "caso"
TIPO_FUMACA = "fumaca"

_DUAS_CASAS = Decimal("0.01")


class SituacaoRodada(StrEnum):
    NA_FILA = "na_fila"
    RODANDO = "rodando"
    CONCLUIDA = "concluida"
    PARCIAL = "parcial"
    FALHOU = "falhou"


class SituacaoCaso(StrEnum):
    """A decisao do admin sobre um caso."""

    APROVADO = "aprovado"
    AJUSTAR = "ajustar"
    ARQUIVADO = "arquivado"


class SituacaoCuradoria(StrEnum):
    """O que a tela mostra: a decisao, ou o motivo de nao haver decisao valida."""

    APROVADO = "aprovado"
    AJUSTAR = "ajustar"
    ARQUIVADO = "arquivado"
    PENDENTE = "pendente"
    PENDENTE_MUDOU = "pendente_mudou"
    """Havia decisao, mas o conteudo do caso mudou desde entao (hash diferente)."""


class AlvoMarcacao(StrEnum):
    CRITERIO = "criterio"
    CHECAGEM = "checagem"


class Gravidade(StrEnum):
    CRITICO = "critico"
    DESEJAVEL = "desejavel"


@dataclass(frozen=True, slots=True)
class Marcacao:
    """Concordo (`concorda=True`) ou Discordo num alvo de uma tentativa de um item da rodada."""

    item_id: str
    tentativa: int
    alvo: AlvoMarcacao
    alvo_id: str
    """Id do criterio do juiz, ou nome da checagem de codigo."""
    concorda: bool
    comentario: str | None = None


@dataclass(frozen=True, slots=True)
class CriterioRubrica:
    id: str
    descricao: str


@dataclass(frozen=True, slots=True)
class DecisaoCaso:
    caso_id: str
    caso_hash: str
    """Hash do conteudo do caso no momento da decisao."""
    situacao: SituacaoCaso
    gravidade: Gravidade
    rubrica: tuple[CriterioRubrica, ...] | None
    """Rubrica reescrita pelo admin; `None` = mantem a do caso."""
    comentario: str | None = None


@dataclass(frozen=True, slots=True)
class Concordancia:
    concordo: int
    discordo: int
    taxa: Decimal | None
    """`concordo / (concordo + discordo)` com 2 casas; `None` sem nenhuma marcacao."""


@dataclass(frozen=True, slots=True)
class Falta:
    tipo: Literal["caso_pendente", "caso_sem_revisao", "concordancia_baixa", "sem_rodada"]
    casos: tuple[str, ...] = ()
    taxa: Decimal | None = None


@dataclass(frozen=True, slots=True)
class Prontidao:
    pronto: bool
    faltas: tuple[Falta, ...]


@dataclass(frozen=True, slots=True)
class Permissao:
    pode: bool
    motivo: Literal["em_andamento", "limite_diario"] | None = None


@dataclass(frozen=True, slots=True)
class RodadaParaLimite:
    situacao: SituacaoRodada
    custo_usd: Decimal


@dataclass(frozen=True, slots=True)
class AlvosTentativa:
    """O que o admin precisa marcar numa tentativa para ela contar como revisada."""

    criterios: tuple[str, ...] = ()
    """Ids dos criterios do juiz (vazio se o juiz nao rodou ou ficou indisponivel)."""
    checagens: tuple[str, ...] = ()
    """Nomes das checagens de codigo que o admin marca: as que reprovaram a tentativa ou, sem
    criterio do juiz e nada reprovado, todas as aplicaveis (`TentativaEval.alvos`)."""


@dataclass(frozen=True, slots=True)
class TentativaParaProntidao:
    numero: int
    valida: bool
    """Sem erro de execucao e executada (a tentativa que contou)."""
    alvos: AlvosTentativa


@dataclass(frozen=True, slots=True)
class ItemParaProntidao:
    item_id: str
    tipo: str
    """`TIPO_CASO` ou `TIPO_FUMACA`."""
    caso_hash: str
    tentativas: tuple[TentativaParaProntidao, ...]


def concordancia(marcacoes: Iterable[Marcacao]) -> Concordancia:
    """Concordancia do juiz com o admin. Discordancia em checagem de codigo nao entra na conta."""
    concordo = discordo = 0
    for m in marcacoes:
        if m.alvo is not AlvoMarcacao.CRITERIO:
            continue
        if m.concorda:
            concordo += 1
        else:
            discordo += 1
    total = concordo + discordo
    if total == 0:
        return Concordancia(0, 0, None)
    taxa = (Decimal(concordo) / Decimal(total)).quantize(_DUAS_CASAS, rounding=ROUND_HALF_UP)
    return Concordancia(concordo, discordo, taxa)


def situacao_curadoria(decisao: DecisaoCaso | None, hash_atual: str) -> SituacaoCuradoria:
    """Sem decisao: pendente. Decisao de outro conteudo (hash diferente): pendente, mudou."""
    if decisao is None:
        return SituacaoCuradoria.PENDENTE
    if decisao.caso_hash != hash_atual:
        return SituacaoCuradoria.PENDENTE_MUDOU
    return SituacaoCuradoria(decisao.situacao.value)


def tentativa_revisada(alvos: AlvosTentativa, marcacoes: Iterable[Marcacao]) -> bool:
    """Todos os criterios do juiz e as checagens de `alvos` estao marcados.

    `marcacoes` sao as da tentativa. Sem nada para marcar (tentativa nao executada, juiz
    indisponivel e nenhuma checagem aplicavel) a tentativa nao conta como revisada: ninguem a viu.
    """
    if not alvos.criterios and not alvos.checagens:
        return False
    marcados = {(m.alvo, m.alvo_id) for m in marcacoes}
    return all((AlvoMarcacao.CRITERIO, c) in marcados for c in alvos.criterios) and all(
        (AlvoMarcacao.CHECAGEM, c) in marcados for c in alvos.checagens
    )


def caso_revisado(item: ItemParaProntidao, marcacoes: Sequence[Marcacao]) -> bool:
    return any(
        t.valida
        and tentativa_revisada(
            t.alvos,
            (m for m in marcacoes if m.item_id == item.item_id and m.tentativa == t.numero),
        )
        for t in item.tentativas
    )


def golden_pronto(
    itens: Sequence[ItemParaProntidao] | None,
    decisoes: Mapping[str, DecisaoCaso],
    marcacoes: Iterable[Marcacao],
) -> Prontidao:
    """O dataset esta pronto quando nao falta nada (ver `Falta`). `itens=None`: sem rodada."""
    if itens is None:
        return Prontidao(False, (Falta("sem_rodada"),))
    marcadas = list(marcacoes)
    pendentes: list[str] = []
    sem_revisao: list[str] = []
    for item in itens:
        if item.tipo != TIPO_CASO:
            continue
        situacao = situacao_curadoria(decisoes.get(item.item_id), item.caso_hash)
        if situacao is SituacaoCuradoria.ARQUIVADO:
            continue
        if situacao is not SituacaoCuradoria.APROVADO:
            pendentes.append(item.item_id)
        if not caso_revisado(item, marcadas):
            sem_revisao.append(item.item_id)
    faltas: list[Falta] = []
    if pendentes:
        faltas.append(Falta("caso_pendente", casos=tuple(pendentes)))
    if sem_revisao:
        faltas.append(Falta("caso_sem_revisao", casos=tuple(sem_revisao)))
    c = concordancia(marcadas)
    # o minimo vale sobre a razao exata: a taxa de 2 casas e so para mostrar (89,5% nao e 90%)
    total = c.concordo + c.discordo
    if total == 0 or Decimal(c.concordo) / Decimal(total) < CONCORDANCIA_MINIMA:
        faltas.append(Falta("concordancia_baixa", taxa=c.taxa))
    return Prontidao(not faltas, tuple(faltas))


def conta_no_limite(situacao: SituacaoRodada, custo_usd: Decimal) -> bool:
    """Rodada que falhou sem gastar nada nao conta no limite do dia."""
    return not (situacao is SituacaoRodada.FALHOU and custo_usd == 0)


def rodadas_no_limite(rodadas_do_dia: Iterable[RodadaParaLimite]) -> int:
    return sum(conta_no_limite(r.situacao, r.custo_usd) for r in rodadas_do_dia)


def pode_rodar(rodadas_do_dia: Iterable[RodadaParaLimite], em_andamento: bool) -> Permissao:
    """Uma rodada por vez e no maximo `LIMITE_RODADAS_DIA` por dia (as de `rodadas_do_dia`)."""
    if em_andamento:
        return Permissao(False, "em_andamento")
    if rodadas_no_limite(rodadas_do_dia) >= LIMITE_RODADAS_DIA:
        return Permissao(False, "limite_diario")
    return Permissao(True)


def inicio_do_dia(agora: datetime) -> datetime:
    """Meia-noite de Brasilia do dia de `agora` (o dia do limite de rodadas)."""
    return datetime.combine(agora.astimezone(FUSO).date(), time.min, tzinfo=FUSO)
