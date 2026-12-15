"""Curadoria do eval da IA (spec 036): rodar, ver, marcar Concordo/Discordo e decidir cada caso.

Portas (`RepositorioEval`, `ExecutorEval`, `FilaEval`) e casos de uso. As regras (concordancia,
golden pronto, limite de rodadas por dia) sao funcoes puras de `app.domain.eval_curadoria`.

A aplicacao nunca carrega os casos do eval: tudo o que a tela mostra vem do banco, gravado pelo
`ExecutorEval` na VPS (o `evals` so e importado dentro da infra). Os dicts de `ItemEval.caso` e
`ItemEval.tentativas` tem o formato do `item_para_dict` do pacote `evals`; o mapeamento deles para
o que a curadoria precisa (`tentativas_do_item`) fica isolado numa funcao so.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Literal, Protocol
from uuid import UUID

from app.application.relogio import RelogioParedePort
from app.domain.eval_curadoria import (
    TETO_RODADA_US,
    TIPO_CASO,
    TIPO_FUMACA,
    AlvoMarcacao,
    AlvosTentativa,
    Concordancia,
    CriterioRubrica,
    DecisaoCaso,
    Gravidade,
    ItemParaProntidao,
    Marcacao,
    Permissao,
    Prontidao,
    RodadaParaLimite,
    SituacaoCaso,
    SituacaoCuradoria,
    SituacaoRodada,
    TentativaParaProntidao,
    caso_revisado,
    concordancia,
    conta_no_limite,
    golden_pronto,
    inicio_do_dia,
    pode_rodar,
    rodadas_no_limite,
    situacao_curadoria,
)
from app.domain.metricas import FUSO

Relogio = RelogioParedePort

VERSAO_EXPORTACAO = 1
MOTIVO_INTERROMPIDA = "interrompida"
MOTIVO_PERDIDA_NA_FILA = "perdida na fila"
MOTIVO_TEMPO_ESGOTADO = "tempo esgotado"
TIMEOUT_JOB_RODADA = timedelta(minutes=60)
"""Timeout do job no worker (o `worker.py` le daqui). Cancelamento depois disso e o do timeout;
antes, e o desligamento do worker (SIGTERM no deploy) e a rodada fica `interrompida`."""
_FOLGA_TIMEOUT = timedelta(minutes=1)
"""O arq conta o timeout desde que pega o job, um pouco antes de a rodada virar `rodando`."""
TEMPO_MAXIMO_RODANDO = timedelta(minutes=65)
"""Acima do timeout do job no worker (60 min): rodada `rodando` mais velha que isso morreu sem
avisar (worker derrubado sem tratar o cancelamento) e e liberada ao pedir rodada nova."""
ESPERA_MAXIMA_NA_FILA = timedelta(minutes=10)
"""O job comeca em segundos (so ha uma rodada por vez). Rodada `na_fila` mais velha que isso
perdeu o job (Redis limpo, worker fora) e, sem esta saida, o indice unico travaria o botao."""
_RODADAS_RECENTES = 100


# --- erros --------------------------------------------------------------------------------------


class RodadaRecusada(Exception):
    """Nao da para pedir outra rodada agora (a rota traduz em 409)."""

    def __init__(self, motivo: Literal["em_andamento", "limite_diario"]) -> None:
        super().__init__(f"rodada recusada: {motivo}")
        self.motivo = motivo


class RodadaNaoEncontrada(Exception):
    def __init__(self, rodada_id: UUID) -> None:
        super().__init__(f"rodada nao encontrada: {rodada_id}")
        self.rodada_id = rodada_id


class ItemNaoEncontrado(Exception):
    def __init__(self, item_id: str) -> None:
        super().__init__(f"item nao encontrado: {item_id}")
        self.item_id = item_id


class MarcacaoInvalida(Exception):
    """A marcacao nao cabe no item (a rota traduz em 422)."""

    def __init__(
        self, motivo: Literal["fumaca", "tentativa_inexistente", "alvo_inexistente"]
    ) -> None:
        super().__init__(f"marcacao invalida: {motivo}")
        self.motivo = motivo


class DecisaoInvalida(Exception):
    """A decisao do caso tem rubrica ou hash invalidos (a rota traduz em 422)."""

    def __init__(
        self,
        motivo: Literal["rubrica_vazia", "id_repetido", "criterio_sem_descricao", "hash_vazio"],
    ) -> None:
        super().__init__(f"decisao invalida: {motivo}")
        self.motivo = motivo


# --- DTOs ---------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class RodadaEval:
    id: UUID
    situacao: SituacaoRodada
    motivo: str | None
    disparada_por: UUID | None
    modelos: Mapping[str, str]
    total_itens: int | None
    """`None` ate o executor planejar a rodada (a API nao conhece os casos)."""
    itens_concluidos: int
    aprovados: int
    custo_usd: Decimal
    conta_no_limite: bool
    avisos: tuple[str, ...]
    criada_em: datetime
    iniciada_em: datetime | None
    concluida_em: datetime | None
    disparada_por_nome: str | None = None
    """Quem disparou (para a tela); preenchido pelo repositorio quando ele sabe."""


@dataclass(frozen=True, slots=True)
class ItemEval:
    """Um caso (ou uma conversa da fumaca) ja executado, como o worker o grava."""

    item_id: str
    tipo: str
    """`TIPO_CASO` ou `TIPO_FUMACA`."""
    titulo: str
    caso_hash: str
    """Vazio na fumaca."""
    gravidade: str
    situacao: str
    """Situacao do eval (aprovado, reprovado, xfail...), nao a da curadoria."""
    taxa: Decimal | None
    caso: dict[str, Any]
    tentativas: list[dict[str, Any]]
    aprovado: bool
    custo_usd: Decimal = Decimal(0)
    """Gasto do item; soma no andamento da rodada (nao e gravado por item)."""


@dataclass(frozen=True, slots=True)
class TentativaEval:
    """O que a curadoria precisa saber de uma tentativa (extraido do dict gravado)."""

    numero: int
    valida: bool
    """Executou sem erro nosso e dentro do teto: so ela conta para a revisao."""
    criterios: tuple[str, ...]
    """Ids dos criterios do juiz."""
    checagens: tuple[str, ...]
    """Nomes de todas as checagens de codigo."""
    aplicaveis: tuple[str, ...]
    """Nomes das checagens que se aplicam."""
    reprovadas: tuple[str, ...]
    """Aplicaveis que reprovaram (`passou` falso)."""

    @property
    def alvos(self) -> AlvosTentativa:
        """Com criterio do juiz ou checagem que reprovou: os criterios e as checagens que
        reprovaram (as que passaram nao pedem marcacao). Sem nenhum dos dois (caso sem rubrica
        ou juiz fora do ar, tudo passando): as checagens aplicaveis, o unico veredito que ha."""
        if self.criterios or self.reprovadas:
            return AlvosTentativa(criterios=self.criterios, checagens=self.reprovadas)
        return AlvosTentativa(checagens=self.aplicaveis)


@dataclass(frozen=True, slots=True)
class MarcacaoGravada:
    marcacao: Marcacao
    admin_id: UUID
    admin_nome: str | None
    marcada_em: datetime


@dataclass(frozen=True, slots=True)
class ResumoExecucao:
    """O que o executor devolve ao terminar (os itens ja foram gravados pelo callback)."""

    custo_usd: Decimal
    modelos: Mapping[str, str]
    avisos: tuple[str, ...] = ()
    falha: str | None = None
    """Motivo, quando a rodada nao rodou (sem chave, estimativa acima do teto...)."""
    parcial: str | None = None
    """Motivo, quando o teto estourou no meio e sobraram casos sem executar."""


@dataclass(frozen=True, slots=True)
class MarcacaoEntrada:
    tentativa: int
    alvo: AlvoMarcacao
    alvo_id: str
    concorda: bool
    comentario: str | None = None


@dataclass(frozen=True, slots=True)
class ResultadoMarcacao:
    caso: Concordancia
    rodada: Concordancia


@dataclass(frozen=True, slots=True)
class ListaRodadas:
    rodadas: tuple[RodadaEval, ...]
    pode_rodar: bool
    motivo: Literal["em_andamento", "limite_diario"] | None
    rodadas_hoje: int


@dataclass(frozen=True, slots=True)
class LinhaCaso:
    item_id: str
    titulo: str
    gravidade: str
    situacao_eval: str
    taxa: Decimal | None
    situacao_curadoria: SituacaoCuradoria
    revisado: bool
    concordancia: Concordancia


@dataclass(frozen=True, slots=True)
class LinhaFumaca:
    item_id: str
    titulo: str
    aprovado: bool


@dataclass(frozen=True, slots=True)
class DetalheRodada:
    rodada: RodadaEval
    concordancia: Concordancia
    prontidao: Prontidao | None
    """So na ultima rodada concluida ou parcial."""
    casos: tuple[LinhaCaso, ...]
    fumaca: tuple[LinhaFumaca, ...]


@dataclass(frozen=True, slots=True)
class DetalheItem:
    item: ItemEval
    marcacoes: tuple[MarcacaoGravada, ...]
    decisao: DecisaoCaso | None
    situacao_curadoria: SituacaoCuradoria | None
    """`None` na fumaca (so leitura, sem decisao)."""


# --- portas -------------------------------------------------------------------------------------


class ExecutorEval(Protocol):
    async def executar(
        self,
        teto_usd: Decimal,
        ao_concluir_item: Callable[[ItemEval], Awaitable[None]],
        ao_planejar: Callable[[int], Awaitable[None]] | None = None,
    ) -> ResumoExecucao:
        """Roda o eval inteiro. Chama `ao_planejar(total)` ao saber quantos itens vai rodar e
        `ao_concluir_item` assim que cada caso (ou conversa da fumaca) termina."""
        ...


class FilaEval(Protocol):
    async def enfileirar(self, rodada_id: UUID) -> None: ...


class RepositorioEval(Protocol):
    async def criar_rodada(self, disparada_por: UUID, total_itens: int | None) -> RodadaEval:
        """Cria a rodada `NA_FILA`. Se outra entrou na fila no mesmo instante (indice unico),
        sobe `RodadaRecusada("em_andamento")`."""
        ...

    async def rodadas(self, limite: int = 30) -> list[RodadaEval]:
        """As mais recentes primeiro."""
        ...

    async def rodadas_desde(self, inicio: datetime) -> list[RodadaEval]: ...

    async def em_andamento(self) -> bool:
        """Ha rodada `NA_FILA` ou `RODANDO`."""
        ...

    async def atualizar_rodada(self, rodada_id: UUID, **campos: Any) -> None:
        """Campos de `RodadaEval`: situacao, motivo, modelos, total_itens, itens_concluidos,
        aprovados, custo_usd, conta_no_limite, avisos, iniciada_em, concluida_em."""
        ...

    async def gravar_item(self, rodada_id: UUID, item: ItemEval) -> None: ...

    async def rodada(self, rodada_id: UUID) -> RodadaEval | None: ...

    async def itens(self, rodada_id: UUID) -> list[ItemEval]: ...

    async def item(self, rodada_id: UUID, item_id: str) -> ItemEval | None: ...

    async def marcacoes(self, rodada_id: UUID) -> list[MarcacaoGravada]: ...

    async def gravar_marcacoes(
        self, rodada_id: UUID, marcacoes: Sequence[Marcacao], admin_id: UUID
    ) -> None:
        """Upsert por (rodada, item, tentativa, alvo, alvo_id): vale a ultima marcacao."""
        ...

    async def decisoes(self) -> dict[str, DecisaoCaso]: ...

    async def gravar_decisao(self, decisao: DecisaoCaso, admin_id: UUID) -> None: ...

    async def ultima_rodada_concluida(self) -> RodadaEval | None:
        """A mais recente `CONCLUIDA` ou `PARCIAL`."""
        ...


# --- mapeamento dos dicts do `evals` (o unico lugar que conhece o formato) ------------


def tentativas_do_item(item: ItemEval) -> tuple[TentativaEval, ...]:
    """Le dos dicts de `item.tentativas` (formato do `_linha` do relatorio do eval de passo):
    `tentativa` (o numero), `erro`, `nao_executado`, `checagens[].nome/aplicavel/passou` e
    `juiz.criterios[].id`. O contrato com o `evals` e conferido em `tests/contract`."""
    saida = []
    for t in item.tentativas:
        checagens = t.get("checagens") or []
        juiz = t.get("juiz") or {}
        saida.append(
            TentativaEval(
                numero=int(t["tentativa"]),
                valida=not t.get("erro") and not t.get("nao_executado"),
                criterios=tuple(str(k["id"]) for k in juiz.get("criterios") or []),
                checagens=tuple(str(c["nome"]) for c in checagens),
                aplicaveis=tuple(str(c["nome"]) for c in checagens if c.get("aplicavel")),
                reprovadas=tuple(
                    str(c["nome"]) for c in checagens if c.get("aplicavel") and not c.get("passou")
                ),
            )
        )
    return tuple(saida)


def _para_prontidao(item: ItemEval) -> ItemParaProntidao:
    return ItemParaProntidao(
        item_id=item.item_id,
        tipo=item.tipo,
        caso_hash=item.caso_hash,
        tentativas=tuple(
            TentativaParaProntidao(t.numero, t.valida, t.alvos) for t in tentativas_do_item(item)
        ),
    )


def _para_limite(rodadas: Sequence[RodadaEval]) -> list[RodadaParaLimite]:
    return [RodadaParaLimite(r.situacao, r.custo_usd) for r in rodadas]


def _texto(valor: str | None) -> str | None:
    limpo = (valor or "").strip()
    return limpo or None


# --- casos de uso -------------------------------------------------------------------------------


async def _liberar_perdidas_na_fila(repo: RepositorioEval, agora: datetime) -> int:
    liberadas = 0
    for rodada in await repo.rodadas(_RODADAS_RECENTES):
        if rodada.situacao is not SituacaoRodada.NA_FILA:
            continue
        if agora - rodada.criada_em <= ESPERA_MAXIMA_NA_FILA:
            continue
        await repo.atualizar_rodada(
            rodada.id,
            situacao=SituacaoRodada.FALHOU,
            motivo=MOTIVO_PERDIDA_NA_FILA,
            conta_no_limite=False,
            concluida_em=agora,
        )
        liberadas += 1
    return liberadas


async def _liberar_rodando_alem_do_tempo(repo: RepositorioEval, agora: datetime) -> int:
    liberadas = 0
    for rodada in await repo.rodadas(_RODADAS_RECENTES):
        if rodada.situacao is not SituacaoRodada.RODANDO:
            continue
        inicio = rodada.iniciada_em or rodada.criada_em
        if agora - inicio <= TEMPO_MAXIMO_RODANDO:
            continue
        await repo.atualizar_rodada(
            rodada.id,
            situacao=SituacaoRodada.FALHOU,
            motivo=MOTIVO_TEMPO_ESGOTADO,
            conta_no_limite=conta_no_limite(SituacaoRodada.FALHOU, rodada.custo_usd),
            concluida_em=agora,
        )
        liberadas += 1
    return liberadas


class PedirRodada:
    def __init__(self, repo: RepositorioEval, fila: FilaEval, relogio: Relogio) -> None:
        self._repo = repo
        self._fila = fila
        self._relogio = relogio

    async def executar(self, admin_id: UUID) -> RodadaEval:
        await _liberar_perdidas_na_fila(self._repo, self._relogio.agora())
        await _liberar_rodando_alem_do_tempo(self._repo, self._relogio.agora())
        inicio = inicio_do_dia(self._relogio.agora())
        do_dia = await self._repo.rodadas_desde(inicio)
        permissao = pode_rodar(_para_limite(do_dia), await self._repo.em_andamento())
        if not permissao.pode:
            assert permissao.motivo is not None
            raise RodadaRecusada(permissao.motivo)
        rodada = await self._repo.criar_rodada(admin_id, None)
        await self._fila.enfileirar(rodada.id)
        return rodada


class ExecutarRodada:
    """Roda a rodada que esta na fila; em outra situacao (job repetido) nao roda de novo."""

    def __init__(self, repo: RepositorioEval, executor: ExecutorEval, relogio: Relogio) -> None:
        self._repo = repo
        self._executor = executor
        self._relogio = relogio

    async def executar(self, rodada_id: UUID) -> None:
        rodada = await self._repo.rodada(rodada_id)
        if rodada is None or rodada.situacao is not SituacaoRodada.NA_FILA:
            return
        iniciada_em = self._relogio.agora()
        await self._repo.atualizar_rodada(
            rodada_id, situacao=SituacaoRodada.RODANDO, iniciada_em=iniciada_em
        )
        feitos = aprovados = 0
        custo = Decimal(0)

        async def planejar(total: int) -> None:
            await self._repo.atualizar_rodada(rodada_id, total_itens=total)

        async def concluir(item: ItemEval) -> None:
            nonlocal feitos, aprovados, custo
            await self._repo.gravar_item(rodada_id, item)
            feitos += 1
            aprovados += item.aprovado
            custo += item.custo_usd
            await self._repo.atualizar_rodada(
                rodada_id, itens_concluidos=feitos, aprovados=aprovados, custo_usd=custo
            )

        try:
            resumo = await self._executor.executar(TETO_RODADA_US, concluir, planejar)
        except asyncio.CancelledError:
            # o arq cancela o job no timeout e no desligamento (SIGTERM do deploy); CancelledError
            # nao e Exception e passaria direto, deixando a rodada `rodando` (o indice unico
            # travaria o botao). O tempo rodado diz qual dos dois foi.
            rodou = self._relogio.agora() - iniciada_em
            esgotou = rodou >= TIMEOUT_JOB_RODADA - _FOLGA_TIMEOUT
            causa = MOTIVO_TEMPO_ESGOTADO if esgotou else MOTIVO_INTERROMPIDA
            await self._terminar(rodada_id, SituacaoRodada.FALHOU, custo, causa)
            raise
        except Exception as erro:
            await self._terminar(
                rodada_id, SituacaoRodada.FALHOU, custo, f"erro: {erro or type(erro).__name__}"
            )
            return
        if resumo.falha is not None:
            situacao, motivo = SituacaoRodada.FALHOU, resumo.falha
        elif resumo.parcial is not None:
            situacao, motivo = SituacaoRodada.PARCIAL, resumo.parcial
        else:
            situacao, motivo = SituacaoRodada.CONCLUIDA, None
        await self._terminar(
            rodada_id,
            situacao,
            resumo.custo_usd,
            motivo,
            modelos=dict(resumo.modelos),
            avisos=tuple(resumo.avisos),
        )

    async def _terminar(
        self,
        rodada_id: UUID,
        situacao: SituacaoRodada,
        custo: Decimal,
        motivo: str | None,
        **extra: Any,
    ) -> None:
        await self._repo.atualizar_rodada(
            rodada_id,
            situacao=situacao,
            motivo=motivo,
            custo_usd=custo,
            conta_no_limite=conta_no_limite(situacao, custo),
            concluida_em=self._relogio.agora(),
            **extra,
        )


class MarcarInterrompidas:
    """Quando o worker sobe, toda rodada que estava rodando (o deploy a matou) vira falha, e a
    que perdeu o job na fila tambem (`MOTIVO_PERDIDA_NA_FILA`)."""

    def __init__(self, repo: RepositorioEval, relogio: Relogio) -> None:
        self._repo = repo
        self._relogio = relogio

    async def executar(self) -> int:
        marcadas = 0
        for rodada in await self._repo.rodadas(_RODADAS_RECENTES):
            if rodada.situacao is not SituacaoRodada.RODANDO:
                continue
            await self._repo.atualizar_rodada(
                rodada.id,
                situacao=SituacaoRodada.FALHOU,
                motivo=MOTIVO_INTERROMPIDA,
                conta_no_limite=conta_no_limite(SituacaoRodada.FALHOU, rodada.custo_usd),
                concluida_em=self._relogio.agora(),
            )
            marcadas += 1
        return marcadas + await _liberar_perdidas_na_fila(self._repo, self._relogio.agora())


class ConsultarEval:
    def __init__(self, repo: RepositorioEval, relogio: Relogio) -> None:
        self._repo = repo
        self._relogio = relogio

    async def rodadas(self) -> ListaRodadas:
        recentes = await self._repo.rodadas()
        do_dia = _para_limite(await self._repo.rodadas_desde(inicio_do_dia(self._relogio.agora())))
        permissao: Permissao = pode_rodar(do_dia, await self._repo.em_andamento())
        return ListaRodadas(
            rodadas=tuple(recentes),
            pode_rodar=permissao.pode,
            motivo=permissao.motivo,
            rodadas_hoje=rodadas_no_limite(do_dia),
        )

    async def rodada(self, rodada_id: UUID) -> DetalheRodada | None:
        rodada = await self._repo.rodada(rodada_id)
        if rodada is None:
            return None
        itens = await self._repo.itens(rodada_id)
        gravadas = await self._repo.marcacoes(rodada_id)
        marcacoes = [g.marcacao for g in gravadas]
        decisoes = await self._repo.decisoes()
        casos = []
        for item in (i for i in itens if i.tipo == TIPO_CASO):
            do_item = [m for m in marcacoes if m.item_id == item.item_id]
            casos.append(
                LinhaCaso(
                    item_id=item.item_id,
                    titulo=item.titulo,
                    gravidade=item.gravidade,
                    situacao_eval=item.situacao,
                    taxa=item.taxa,
                    situacao_curadoria=situacao_curadoria(
                        decisoes.get(item.item_id), item.caso_hash
                    ),
                    revisado=caso_revisado(_para_prontidao(item), do_item),
                    concordancia=concordancia(do_item),
                )
            )
        fumaca = tuple(
            LinhaFumaca(i.item_id, i.titulo, i.aprovado) for i in itens if i.tipo == TIPO_FUMACA
        )
        ultima = await self._repo.ultima_rodada_concluida()
        prontidao = (
            golden_pronto([_para_prontidao(i) for i in itens], decisoes, marcacoes)
            if ultima is not None and ultima.id == rodada_id
            else None
        )
        return DetalheRodada(
            rodada=rodada,
            concordancia=concordancia(marcacoes),
            prontidao=prontidao,
            casos=tuple(casos),
            fumaca=fumaca,
        )

    async def item(self, rodada_id: UUID, item_id: str) -> DetalheItem | None:
        item = await self._repo.item(rodada_id, item_id)
        if item is None:
            return None
        marcacoes = tuple(
            g for g in await self._repo.marcacoes(rodada_id) if g.marcacao.item_id == item_id
        )
        if item.tipo == TIPO_FUMACA:
            return DetalheItem(item, marcacoes, None, None)
        decisao = (await self._repo.decisoes()).get(item_id)
        return DetalheItem(item, marcacoes, decisao, situacao_curadoria(decisao, item.caso_hash))


class MarcarConcordancia:
    def __init__(self, repo: RepositorioEval) -> None:
        self._repo = repo

    async def executar(
        self,
        rodada_id: UUID,
        item_id: str,
        marcacoes: Sequence[MarcacaoEntrada],
        admin_id: UUID,
    ) -> ResultadoMarcacao:
        if await self._repo.rodada(rodada_id) is None:
            raise RodadaNaoEncontrada(rodada_id)
        item = await self._repo.item(rodada_id, item_id)
        if item is None:
            raise ItemNaoEncontrado(item_id)
        if item.tipo == TIPO_FUMACA:
            raise MarcacaoInvalida("fumaca")
        tentativas = {t.numero: t for t in tentativas_do_item(item)}
        novas = []
        for m in marcacoes:
            tentativa = tentativas.get(m.tentativa)
            if tentativa is None:
                raise MarcacaoInvalida("tentativa_inexistente")
            existentes = (
                tentativa.criterios if m.alvo is AlvoMarcacao.CRITERIO else tentativa.checagens
            )
            if m.alvo_id not in existentes:
                raise MarcacaoInvalida("alvo_inexistente")
            novas.append(
                Marcacao(item_id, m.tentativa, m.alvo, m.alvo_id, m.concorda, _texto(m.comentario))
            )
        await self._repo.gravar_marcacoes(rodada_id, novas, admin_id)
        todas = [g.marcacao for g in await self._repo.marcacoes(rodada_id)]
        return ResultadoMarcacao(
            caso=concordancia(m for m in todas if m.item_id == item_id),
            rodada=concordancia(todas),
        )


class DecidirCaso:
    def __init__(self, repo: RepositorioEval) -> None:
        self._repo = repo

    async def executar(
        self,
        admin_id: UUID,
        caso_id: str,
        *,
        caso_hash: str,
        situacao: SituacaoCaso,
        gravidade: Gravidade,
        rubrica: Sequence[CriterioRubrica] | None = None,
        comentario: str | None = None,
    ) -> DecisaoCaso:
        if not caso_hash.strip():
            raise DecisaoInvalida("hash_vazio")
        decisao = DecisaoCaso(
            caso_id=caso_id,
            caso_hash=caso_hash.strip(),
            situacao=situacao,
            gravidade=gravidade,
            rubrica=None if rubrica is None else _rubrica_valida(rubrica),
            comentario=_texto(comentario),
        )
        await self._repo.gravar_decisao(decisao, admin_id)
        return decisao


def _rubrica_valida(rubrica: Sequence[CriterioRubrica]) -> tuple[CriterioRubrica, ...]:
    if not rubrica:
        raise DecisaoInvalida("rubrica_vazia")
    limpa: list[CriterioRubrica] = []
    for c in rubrica:
        id_, descricao = c.id.strip(), c.descricao.strip()
        if not id_ or not descricao:
            raise DecisaoInvalida("criterio_sem_descricao")
        if any(id_ == outro.id for outro in limpa):
            raise DecisaoInvalida("id_repetido")
        limpa.append(CriterioRubrica(id_, descricao))
    return tuple(limpa)


class ExportarCuradoria:
    """O arquivo da curadoria (versao 1): as decisoes dos casos da ultima rodada concluida,
    as rubricas reescritas, as discordancias (de criterio e de checagem) e a concordancia."""

    def __init__(self, repo: RepositorioEval, relogio: Relogio) -> None:
        self._repo = repo
        self._relogio = relogio

    async def executar(self) -> dict[str, Any]:
        decisoes = await self._repo.decisoes()
        rodada = await self._repo.ultima_rodada_concluida()
        base: dict[str, Any] = {
            "versao": VERSAO_EXPORTACAO,
            "exportado_em": self._relogio.agora().astimezone(FUSO).isoformat(),
        }
        if rodada is None:
            sem_rodada = [_caso_so_da_decisao(d) for _, d in sorted(decisoes.items())]
            return {
                **base,
                "rodada": None,
                "concordancia": _concordancia_json(concordancia([])),
                "casos": sem_rodada,
            }
        itens = await self._repo.itens(rodada.id)
        marcacoes = [g.marcacao for g in await self._repo.marcacoes(rodada.id)]
        casos = [
            _caso_exportado(i, decisoes.get(i.item_id), marcacoes)
            for i in sorted(itens, key=lambda i: i.item_id)
            if i.tipo == TIPO_CASO
        ]
        concluida = rodada.concluida_em
        return {
            **base,
            "rodada": {
                "id": str(rodada.id),
                "concluida_em": None
                if concluida is None
                else concluida.astimezone(FUSO).isoformat(),
                "modelos": dict(rodada.modelos),
            },
            "concordancia": _concordancia_json(concordancia(marcacoes)),
            "casos": casos,
        }


def _concordancia_json(c: Concordancia) -> dict[str, Any]:
    return {
        "concordo": c.concordo,
        "discordo": c.discordo,
        "taxa": None if c.taxa is None else str(c.taxa),
    }


def _rubrica_json(decisao: DecisaoCaso) -> list[dict[str, str]] | None:
    if decisao.rubrica is None:
        return None
    return [{"id": c.id, "descricao": c.descricao} for c in decisao.rubrica]


def _caso_exportado(
    item: ItemEval, decisao: DecisaoCaso | None, marcacoes: Sequence[Marcacao]
) -> dict[str, Any]:
    situacao = situacao_curadoria(decisao, item.caso_hash)
    valida = decisao is not None and situacao.value == decisao.situacao.value
    discordancias = sorted(
        (m for m in marcacoes if m.item_id == item.item_id and not m.concorda),
        key=lambda m: (m.tentativa, m.alvo.value, m.alvo_id),
    )
    return {
        "id": item.item_id,
        "hash": item.caso_hash,
        "situacao": situacao.value if valida else SituacaoCuradoria.PENDENTE.value,
        "gravidade": decisao.gravidade.value if decisao is not None and valida else item.gravidade,
        "rubrica": _rubrica_json(decisao) if decisao is not None and valida else None,
        "comentario": decisao.comentario if decisao is not None and valida else None,
        "discordancias": [
            {
                "tentativa": m.tentativa,
                "alvo": m.alvo.value,
                "alvo_id": m.alvo_id,
                "comentario": m.comentario,
            }
            for m in discordancias
        ],
    }


def _caso_so_da_decisao(decisao: DecisaoCaso) -> dict[str, Any]:
    return {
        "id": decisao.caso_id,
        "hash": decisao.caso_hash,
        "situacao": decisao.situacao.value,
        "gravidade": decisao.gravidade.value,
        "rubrica": _rubrica_json(decisao),
        "comentario": decisao.comentario,
        "discordancias": [],
    }
