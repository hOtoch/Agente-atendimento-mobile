"""Casos de uso da curadoria do eval (spec 036, T1): fila, execucao, marcacao e exportacao."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.application.eval_curadoria import (
    TIMEOUT_JOB_RODADA,
    ConsultarEval,
    DecidirCaso,
    DecisaoInvalida,
    ExecutarRodada,
    ExportarCuradoria,
    ItemEval,
    ItemNaoEncontrado,
    MarcacaoEntrada,
    MarcacaoGravada,
    MarcacaoInvalida,
    MarcarConcordancia,
    MarcarInterrompidas,
    PedirRodada,
    ResumoExecucao,
    RodadaEval,
    RodadaNaoEncontrada,
    RodadaRecusada,
    tentativas_do_item,
)
from app.application.relogio import RelogioParedeFalso
from app.domain.eval_curadoria import (
    AlvoMarcacao,
    CriterioRubrica,
    DecisaoCaso,
    Gravidade,
    ItemParaProntidao,
    Marcacao,
    SituacaoCaso,
    SituacaoCuradoria,
    SituacaoRodada,
    TentativaParaProntidao,
    caso_revisado,
)

ADMIN = uuid4()
OUTRO_ADMIN = uuid4()
# terca 2026-12-15, 10:00 em Brasilia
AGORA = datetime(2026, 12, 15, 13, 0, tzinfo=UTC)
HASH = "sha256:aaa"


# --- fakes --------------------------------------------------------------------------------------


def _rodada(
    situacao: SituacaoRodada = SituacaoRodada.CONCLUIDA,
    *,
    custo: str = "0.27",
    criada_em: datetime = AGORA,
    id_: UUID | None = None,
) -> RodadaEval:
    return RodadaEval(
        id=id_ or uuid4(),
        situacao=situacao,
        motivo=None,
        disparada_por=ADMIN,
        modelos={"agente": "gpt-6-luna", "juiz": "gpt-6-luna"},
        total_itens=None,
        itens_concluidos=0,
        aprovados=0,
        custo_usd=Decimal(custo),
        conta_no_limite=True,
        avisos=(),
        criada_em=criada_em,
        iniciada_em=None,
        concluida_em=None,
    )


def _tentativa(
    numero: int = 1,
    *,
    criterios: Sequence[str] = ("k1", "k2"),
    checagens: Sequence[tuple[str, bool]] = (("preco", True), ("nao_aplica", False)),
    erro: str | None = None,
    juiz: bool = True,
    reprovadas: Sequence[str] = (),
) -> dict[str, Any]:
    return {
        "tentativa": numero,
        "aprovado": erro is None,
        "erro": erro,
        "checagens": [
            {"nome": n, "passou": n not in reprovadas, "aplicavel": a, "motivo": ""}
            for n, a in checagens
        ],
        "juiz": {
            "aprovado": True,
            "erro": None,
            "indisponivel": False,
            "criterios": [{"id": k, "aprovado": True, "motivo": "ok"} for k in criterios],
        }
        if juiz
        else None,
        "transcricao": [],
    }


def _item(
    item_id: str = "c1",
    *,
    tipo: str = "caso",
    hash_: str | None = None,
    tentativas: Sequence[dict[str, Any]] | None = None,
    aprovado: bool = True,
    custo: str = "0.005",
) -> ItemEval:
    return ItemEval(
        item_id=item_id,
        tipo=tipo,
        titulo=f"Caso {item_id}",
        caso_hash=(HASH if tipo == "caso" else "") if hash_ is None else hash_,
        gravidade="critico",
        situacao="aprovado" if aprovado else "reprovado",
        taxa=Decimal("1.000"),
        caso={"id": item_id},
        tentativas=list(tentativas) if tentativas is not None else [_tentativa(1), _tentativa(2)],
        aprovado=aprovado,
        custo_usd=Decimal(custo),
    )


class RepoFalso:
    def __init__(self) -> None:
        self._rodadas: dict[UUID, RodadaEval] = {}
        self._itens: dict[UUID, dict[str, ItemEval]] = {}
        self._marcas: dict[UUID, dict[tuple[str, int, AlvoMarcacao, str], MarcacaoGravada]] = {}
        self._decisoes: dict[str, DecisaoCaso] = {}
        self.consultas_desde: list[datetime] = []
        self.atualizacoes: list[tuple[UUID, dict[str, Any]]] = []

    def adicionar(self, rodada: RodadaEval, itens: Sequence[ItemEval] = ()) -> RodadaEval:
        self._rodadas[rodada.id] = rodada
        self._itens[rodada.id] = {i.item_id: i for i in itens}
        return rodada

    async def criar_rodada(self, disparada_por: UUID, total_itens: int | None) -> RodadaEval:
        rodada = replace(
            _rodada(SituacaoRodada.NA_FILA, custo="0"),
            disparada_por=disparada_por,
            total_itens=total_itens,
        )
        return self.adicionar(rodada)

    async def rodadas(self, limite: int = 30) -> list[RodadaEval]:
        todas = sorted(self._rodadas.values(), key=lambda r: r.criada_em, reverse=True)
        return todas[:limite]

    async def rodadas_desde(self, inicio: datetime) -> list[RodadaEval]:
        self.consultas_desde.append(inicio)
        return [r for r in self._rodadas.values() if r.criada_em >= inicio]

    async def em_andamento(self) -> bool:
        return any(
            r.situacao in (SituacaoRodada.NA_FILA, SituacaoRodada.RODANDO)
            for r in self._rodadas.values()
        )

    async def atualizar_rodada(self, rodada_id: UUID, **campos: Any) -> None:
        self.atualizacoes.append((rodada_id, dict(campos)))
        self._rodadas[rodada_id] = replace(self._rodadas[rodada_id], **campos)

    async def gravar_item(self, rodada_id: UUID, item: ItemEval) -> None:
        self._itens.setdefault(rodada_id, {})[item.item_id] = item

    async def rodada(self, rodada_id: UUID) -> RodadaEval | None:
        return self._rodadas.get(rodada_id)

    async def itens(self, rodada_id: UUID) -> list[ItemEval]:
        return list(self._itens.get(rodada_id, {}).values())

    async def item(self, rodada_id: UUID, item_id: str) -> ItemEval | None:
        return self._itens.get(rodada_id, {}).get(item_id)

    async def marcacoes(self, rodada_id: UUID) -> list[MarcacaoGravada]:
        return list(self._marcas.get(rodada_id, {}).values())

    async def gravar_marcacoes(
        self, rodada_id: UUID, marcacoes: Sequence[Marcacao], admin_id: UUID
    ) -> None:
        guardadas = self._marcas.setdefault(rodada_id, {})
        for m in marcacoes:
            chave = (m.item_id, m.tentativa, m.alvo, m.alvo_id)
            guardadas[chave] = MarcacaoGravada(m, admin_id, None, AGORA)

    async def decisoes(self) -> dict[str, DecisaoCaso]:
        return dict(self._decisoes)

    async def gravar_decisao(self, decisao: DecisaoCaso, admin_id: UUID) -> None:
        self._decisoes[decisao.caso_id] = decisao

    async def ultima_rodada_concluida(self) -> RodadaEval | None:
        boas = [
            r
            for r in self._rodadas.values()
            if r.situacao in (SituacaoRodada.CONCLUIDA, SituacaoRodada.PARCIAL)
        ]
        return max(boas, key=lambda r: r.criada_em, default=None)


class FilaFalsa:
    def __init__(self) -> None:
        self.enfileiradas: list[UUID] = []

    async def enfileirar(self, rodada_id: UUID) -> None:
        self.enfileiradas.append(rodada_id)


class ExecutorFalso:
    def __init__(
        self,
        itens: Sequence[ItemEval] = (),
        resumo: ResumoExecucao | None = None,
        erro: BaseException | None = None,
    ) -> None:
        self.itens = list(itens)
        self.resumo = resumo or ResumoExecucao(custo_usd=Decimal("0.27"), modelos={"agente": "m"})
        self.erro = erro
        self.chamadas: list[Decimal] = []
        self.vistas_no_callback: list[RodadaEval] = []
        self.repo: RepoFalso | None = None
        self.rodada_id: UUID | None = None

    async def executar(
        self,
        teto_usd: Decimal,
        ao_concluir_item: Callable[[ItemEval], Awaitable[None]],
        ao_planejar: Callable[[int], Awaitable[None]] | None = None,
    ) -> ResumoExecucao:
        self.chamadas.append(teto_usd)
        if ao_planejar is not None:
            await ao_planejar(len(self.itens))
        for item in self.itens:
            await ao_concluir_item(item)
            if self.repo is not None and self.rodada_id is not None:
                atual = await self.repo.rodada(self.rodada_id)
                assert atual is not None
                self.vistas_no_callback.append(atual)
        if self.erro is not None:
            raise self.erro
        return self.resumo


def _relogio() -> RelogioParedeFalso:
    return RelogioParedeFalso(AGORA)


@pytest.fixture
def repo() -> RepoFalso:
    return RepoFalso()


# --- PedirRodada --------------------------------------------------------------------------------


async def test_pedir_rodada_enfileira(repo: RepoFalso) -> None:
    fila = FilaFalsa()
    rodada = await PedirRodada(repo, fila, _relogio()).executar(ADMIN)
    assert rodada.situacao is SituacaoRodada.NA_FILA
    assert rodada.disparada_por == ADMIN
    assert fila.enfileiradas == [rodada.id]


async def test_pedir_rodada_recusa_com_outra_em_andamento(repo: RepoFalso) -> None:
    repo.adicionar(_rodada(SituacaoRodada.RODANDO, custo="0"))
    fila = FilaFalsa()
    with pytest.raises(RodadaRecusada) as erro:
        await PedirRodada(repo, fila, _relogio()).executar(ADMIN)
    assert erro.value.motivo == "em_andamento"
    assert fila.enfileiradas == []


async def test_pedir_rodada_recusa_no_limite_diario(repo: RepoFalso) -> None:
    for _ in range(3):
        repo.adicionar(_rodada(SituacaoRodada.CONCLUIDA))
    fila = FilaFalsa()
    with pytest.raises(RodadaRecusada) as erro:
        await PedirRodada(repo, fila, _relogio()).executar(ADMIN)
    assert erro.value.motivo == "limite_diario"
    assert fila.enfileiradas == []


async def test_falha_sem_gastar_nao_conta_no_limite(repo: RepoFalso) -> None:
    for _ in range(2):
        repo.adicionar(_rodada(SituacaoRodada.CONCLUIDA))
    for _ in range(4):
        repo.adicionar(_rodada(SituacaoRodada.FALHOU, custo="0"))
    rodada = await PedirRodada(repo, FilaFalsa(), _relogio()).executar(ADMIN)
    assert rodada.situacao is SituacaoRodada.NA_FILA


async def test_pedir_rodada_conta_so_o_dia_de_brasilia(repo: RepoFalso) -> None:
    # 01:00 UTC de 15/12 = 22:00 de 14/12 em Brasilia; o dia de Brasilia comeca 03:00 UTC
    relogio = RelogioParedeFalso(datetime(2026, 12, 15, 13, 0, tzinfo=UTC))
    ontem_a_noite = datetime(2026, 12, 15, 1, 0, tzinfo=UTC)
    for _ in range(3):
        repo.adicionar(_rodada(SituacaoRodada.CONCLUIDA, criada_em=ontem_a_noite))
    rodada = await PedirRodada(repo, FilaFalsa(), relogio).executar(ADMIN)
    assert rodada.situacao is SituacaoRodada.NA_FILA
    assert repo.consultas_desde == [datetime(2026, 12, 15, 3, 0, tzinfo=UTC)]


# --- ExecutarRodada -----------------------------------------------------------------------------


async def test_executar_rodada_grava_itens_e_andamento(repo: RepoFalso) -> None:
    rodada = repo.adicionar(_rodada(SituacaoRodada.NA_FILA, custo="0"))
    itens = [
        _item("c1", aprovado=True),
        _item("c2", aprovado=False),
        _item("fumaca_1", tipo="fumaca", aprovado=True),
    ]
    executor = ExecutorFalso(
        itens,
        ResumoExecucao(
            custo_usd=Decimal("0.2750"),
            modelos={"agente": "gpt-6-luna", "juiz": "gpt-6-luna"},
            avisos=("aviso",),
        ),
    )
    executor.repo, executor.rodada_id = repo, rodada.id
    await ExecutarRodada(repo, executor, _relogio()).executar(rodada.id)

    assert executor.chamadas == [Decimal("1.00")]
    assert {i.item_id for i in await repo.itens(rodada.id)} == {"c1", "c2", "fumaca_1"}
    andamento = [(r.itens_concluidos, r.aprovados) for r in executor.vistas_no_callback]
    assert andamento == [(1, 1), (2, 1), (3, 2)]
    assert [r.situacao for r in executor.vistas_no_callback] == [SituacaoRodada.RODANDO] * 3
    assert [r.total_itens for r in executor.vistas_no_callback] == [3, 3, 3]
    assert executor.vistas_no_callback[0].custo_usd == Decimal("0.005")
    final = await repo.rodada(rodada.id)
    assert final is not None
    assert final.situacao is SituacaoRodada.CONCLUIDA
    assert final.custo_usd == Decimal("0.2750")
    assert final.avisos == ("aviso",)
    assert final.modelos == {"agente": "gpt-6-luna", "juiz": "gpt-6-luna"}
    assert final.iniciada_em == AGORA
    assert final.concluida_em == AGORA
    assert final.conta_no_limite is True


async def test_executar_rodada_parcial(repo: RepoFalso) -> None:
    rodada = repo.adicionar(_rodada(SituacaoRodada.NA_FILA, custo="0"))
    resumo = ResumoExecucao(
        custo_usd=Decimal("1.02"), modelos={}, parcial="teto de custo atingido (US$ 1.00)"
    )
    await ExecutarRodada(repo, ExecutorFalso([_item()], resumo), _relogio()).executar(rodada.id)
    final = await repo.rodada(rodada.id)
    assert final is not None
    assert final.situacao is SituacaoRodada.PARCIAL
    assert final.motivo == "teto de custo atingido (US$ 1.00)"
    assert final.conta_no_limite is True


async def test_executar_rodada_falhou_sem_gastar_nao_conta(repo: RepoFalso) -> None:
    rodada = repo.adicionar(_rodada(SituacaoRodada.NA_FILA, custo="0"))
    resumo = ResumoExecucao(custo_usd=Decimal("0"), modelos={}, falha="estimativa acima do teto")
    await ExecutarRodada(repo, ExecutorFalso([], resumo), _relogio()).executar(rodada.id)
    final = await repo.rodada(rodada.id)
    assert final is not None
    assert final.situacao is SituacaoRodada.FALHOU
    assert final.motivo == "estimativa acima do teto"
    assert final.custo_usd == Decimal("0")
    assert final.conta_no_limite is False


async def test_executar_rodada_excecao_vira_falhou_com_o_gasto_ate_ali(repo: RepoFalso) -> None:
    rodada = repo.adicionar(_rodada(SituacaoRodada.NA_FILA, custo="0"))
    executor = ExecutorFalso([_item("c1", custo="0.04")], erro=RuntimeError("provedor fora"))
    await ExecutarRodada(repo, executor, _relogio()).executar(rodada.id)
    final = await repo.rodada(rodada.id)
    assert final is not None
    assert final.situacao is SituacaoRodada.FALHOU
    assert final.motivo is not None and "provedor fora" in final.motivo
    assert final.custo_usd == Decimal("0.04")
    assert final.conta_no_limite is True
    assert final.concluida_em == AGORA


@pytest.mark.parametrize(
    "situacao",
    [
        SituacaoRodada.RODANDO,
        SituacaoRodada.CONCLUIDA,
        SituacaoRodada.PARCIAL,
        SituacaoRodada.FALHOU,
    ],
)
async def test_executar_rodada_so_executa_na_fila(
    repo: RepoFalso, situacao: SituacaoRodada
) -> None:
    rodada = repo.adicionar(_rodada(situacao))
    executor = ExecutorFalso([_item()])
    await ExecutarRodada(repo, executor, _relogio()).executar(rodada.id)
    assert executor.chamadas == []
    assert repo.atualizacoes == []


async def test_executar_rodada_inexistente_nao_faz_nada(repo: RepoFalso) -> None:
    executor = ExecutorFalso([_item()])
    await ExecutarRodada(repo, executor, _relogio()).executar(uuid4())
    assert executor.chamadas == []


# --- MarcarInterrompidas ------------------------------------------------------------------------


async def test_marcar_interrompidas(repo: RepoFalso) -> None:
    gastou = repo.adicionar(_rodada(SituacaoRodada.RODANDO, custo="0.12"))
    sem_gasto = repo.adicionar(_rodada(SituacaoRodada.RODANDO, custo="0"))
    na_fila = repo.adicionar(_rodada(SituacaoRodada.NA_FILA, custo="0"))
    concluida = repo.adicionar(_rodada(SituacaoRodada.CONCLUIDA))

    quantas = await MarcarInterrompidas(repo, _relogio()).executar()

    assert quantas == 2
    r1, r2 = await repo.rodada(gastou.id), await repo.rodada(sem_gasto.id)
    assert r1 is not None and r2 is not None
    assert (r1.situacao, r1.motivo, r1.conta_no_limite) == (
        SituacaoRodada.FALHOU,
        "interrompida",
        True,
    )
    assert (r2.situacao, r2.motivo, r2.conta_no_limite) == (
        SituacaoRodada.FALHOU,
        "interrompida",
        False,
    )
    assert r1.concluida_em == AGORA
    assert (await repo.rodada(na_fila.id)) == na_fila
    assert (await repo.rodada(concluida.id)) == concluida


# --- tentativas_do_item (o mapeamento dos dicts do `evals`) ----------------------


def test_tentativas_do_item_le_alvos_do_dict() -> None:
    item = _item(
        tentativas=[
            _tentativa(1),
            _tentativa(2, erro="quebrou"),
            _tentativa(3, juiz=False, checagens=(("a", False),)),
        ]
    )
    t1, t2, t3 = tentativas_do_item(item)
    assert (t1.numero, t1.valida) == (1, True)
    assert t1.criterios == ("k1", "k2")
    assert t1.checagens == ("preco", "nao_aplica")
    assert t1.aplicaveis == ("preco",)
    assert t1.reprovadas == ()
    assert t2.valida is False
    assert t3.criterios == () and t3.aplicaveis == () and t3.reprovadas == ()


def test_tentativas_do_item_reprovadas_sao_as_aplicaveis_que_nao_passaram() -> None:
    item = _item(
        tentativas=[
            _tentativa(
                1,
                checagens=(("preco", True), ("nao_aplica", False), ("tom", True)),
                reprovadas=("nao_aplica", "tom"),
            )
        ]
    )
    (t1,) = tentativas_do_item(item)
    assert t1.reprovadas == ("tom",)  # "nao_aplica" nao se aplica: nao entra
    assert t1.alvos.checagens == ("tom",)
    assert t1.alvos.criterios == ("k1", "k2")


def test_tentativa_nao_executada_nao_e_valida() -> None:
    item = _item(
        tentativas=[{"tentativa": 1, "erro": None, "nao_executado": "teto", "checagens": []}]
    )
    assert tentativas_do_item(item)[0].valida is False


# --- ConsultarEval ------------------------------------------------------------------------------


def _marca(
    item: str = "c1",
    tentativa: int = 1,
    alvo: AlvoMarcacao = AlvoMarcacao.CRITERIO,
    alvo_id: str = "k1",
    concorda: bool = True,
) -> Marcacao:
    return Marcacao(item, tentativa, alvo, alvo_id, concorda, None)


async def _revisar_tudo(
    repo: RepoFalso, rodada: RodadaEval, item_id: str, concorda: bool = True
) -> None:
    await repo.gravar_marcacoes(
        rodada.id,
        [
            _marca(item_id, 1, AlvoMarcacao.CRITERIO, "k1", concorda),
            _marca(item_id, 1, AlvoMarcacao.CRITERIO, "k2", True),
            _marca(item_id, 1, AlvoMarcacao.CHECAGEM, "preco", True),
        ],
        ADMIN,
    )


async def _marcar_criterios(repo: RepoFalso, rodada: RodadaEval, item_id: str) -> None:
    await repo.gravar_marcacoes(
        rodada.id,
        [_marca(item_id, 1, AlvoMarcacao.CRITERIO, k, True) for k in ("k1", "k2", "k3", "k4")],
        ADMIN,
    )


def _revisado(item: ItemEval, marcacoes: Sequence[Marcacao]) -> bool:
    return caso_revisado(
        ItemParaProntidao(
            item.item_id,
            item.tipo,
            item.caso_hash,
            tuple(
                TentativaParaProntidao(t.numero, t.valida, t.alvos)
                for t in tentativas_do_item(item)
            ),
        ),
        marcacoes,
    )


def test_tentativa_revisada_sem_marcar_checagens_que_passaram() -> None:
    """EQ-274: juiz com 4 criterios e 3 checagens que passaram; so os criterios bastam."""
    item = _item(
        tentativas=[
            _tentativa(
                1,
                criterios=("k1", "k2", "k3", "k4"),
                checagens=(("a", True), ("b", True), ("c", True)),
            )
        ]
    )
    so_criterios = [_marca("c1", 1, AlvoMarcacao.CRITERIO, k) for k in ("k1", "k2", "k3", "k4")]
    assert _revisado(item, so_criterios) is True
    assert _revisado(item, so_criterios[:3]) is False  # falta um criterio


def test_tentativa_reprovada_por_checagem_revisada_com_a_checagem() -> None:
    """EQ-274: reprovou na checagem `x`, o juiz nao rodou; marcar `x` revisa."""
    item = _item(
        tentativas=[_tentativa(1, criterios=(), checagens=(("x", True),), reprovadas=("x",))]
    )
    assert _revisado(item, []) is False
    assert _revisado(item, [_marca("c1", 1, AlvoMarcacao.CHECAGEM, "x")]) is True


def test_sem_criterio_do_juiz_revisa_marcando_as_checagens_aplicaveis() -> None:
    """Spec 039 (2026-12-15, visto na tela local): 10 dos 48 casos nao tem rubrica, so
    checagens; com todas passando nao sobrava nada para marcar e o caso nunca contava como
    revisado. Sem criterio do juiz (sem rubrica ou juiz fora do ar), as aplicaveis viram o
    que se marca."""
    item = _item(
        tentativas=[_tentativa(1, criterios=(), checagens=(("x", True), ("y", True), ("z", False)))]
    )
    assert _revisado(item, [_marca("c1", 1, AlvoMarcacao.CHECAGEM, "x")]) is False
    marcadas = [_marca("c1", 1, AlvoMarcacao.CHECAGEM, c) for c in ("x", "y")]
    assert _revisado(item, marcadas) is True


def test_checagem_que_reprovou_basta_mesmo_com_outras_aplicaveis() -> None:
    item = _item(
        tentativas=[
            _tentativa(1, criterios=(), checagens=(("x", True), ("y", True)), reprovadas=("x",))
        ]
    )
    assert _revisado(item, [_marca("c1", 1, AlvoMarcacao.CHECAGEM, "x")]) is True


def test_sem_criterio_nem_checagem_aplicavel_nao_e_revisada() -> None:
    item = _item(tentativas=[_tentativa(1, criterios=(), checagens=(("z", False),))])
    assert _revisado(item, []) is False


async def test_golden_pronto_com_so_criterios_marcados(repo: RepoFalso) -> None:
    rodada = repo.adicionar(
        _rodada(),
        [
            _item(
                c,
                tentativas=[
                    _tentativa(
                        1,
                        criterios=("k1", "k2", "k3", "k4"),
                        checagens=(("a", True), ("b", True), ("c", True)),
                    )
                ],
            )
            for c in ("c1", "c2")
        ],
    )
    for c in ("c1", "c2"):
        await _marcar_criterios(repo, rodada, c)
        await repo.gravar_decisao(
            DecisaoCaso(c, HASH, SituacaoCaso.APROVADO, Gravidade.CRITICO, None), ADMIN
        )
    d = await ConsultarEval(repo, _relogio()).rodada(rodada.id)
    assert d is not None and d.prontidao is not None
    assert all(c.revisado for c in d.casos)
    assert d.prontidao.pronto is True


async def test_consultar_lista_com_permissao(repo: RepoFalso) -> None:
    for _ in range(3):
        repo.adicionar(_rodada(SituacaoRodada.CONCLUIDA))
    repo.adicionar(_rodada(SituacaoRodada.FALHOU, custo="0"))
    lista = await ConsultarEval(repo, _relogio()).rodadas()
    assert len(lista.rodadas) == 4
    assert lista.pode_rodar is False
    assert lista.motivo == "limite_diario"
    assert lista.rodadas_hoje == 3


async def test_consultar_lista_pode_rodar(repo: RepoFalso) -> None:
    lista = await ConsultarEval(repo, _relogio()).rodadas()
    assert (lista.pode_rodar, lista.motivo, lista.rodadas_hoje) == (True, None, 0)


async def test_consultar_rodada_com_indicadores_e_prontidao_na_ultima(repo: RepoFalso) -> None:
    antiga = repo.adicionar(
        _rodada(criada_em=AGORA - timedelta(days=1)), [_item("c1"), _item("c2")]
    )
    ultima = repo.adicionar(
        _rodada(),
        [
            _item("c1"),
            _item("c2", aprovado=False),
            _item("fumaca_1", tipo="fumaca"),
        ],
    )
    await _revisar_tudo(repo, ultima, "c1", concorda=False)  # 1 discordo, 1 concordo no juiz
    await repo.gravar_decisao(
        DecisaoCaso("c1", HASH, SituacaoCaso.APROVADO, Gravidade.CRITICO, None), ADMIN
    )
    consulta = ConsultarEval(repo, _relogio())

    d = await consulta.rodada(ultima.id)
    assert d is not None
    assert (d.concordancia.concordo, d.concordancia.discordo) == (1, 1)
    assert d.concordancia.taxa == Decimal("0.50")
    assert [c.item_id for c in d.casos] == ["c1", "c2"]
    c1, c2 = d.casos
    assert c1.situacao_curadoria is SituacaoCuradoria.APROVADO
    assert c1.revisado is True
    assert c1.concordancia.taxa == Decimal("0.50")
    assert c2.situacao_curadoria is SituacaoCuradoria.PENDENTE
    assert c2.revisado is False
    assert c2.situacao_eval == "reprovado"
    assert [(f.item_id, f.aprovado) for f in d.fumaca] == [("fumaca_1", True)]
    assert d.prontidao is not None
    assert d.prontidao.pronto is False
    assert {f.tipo for f in d.prontidao.faltas} == {
        "caso_pendente",
        "caso_sem_revisao",
        "concordancia_baixa",
    }

    antiga_d = await consulta.rodada(antiga.id)
    assert antiga_d is not None
    assert antiga_d.prontidao is None


async def test_consultar_rodada_golden_pronto(repo: RepoFalso) -> None:
    rodada = repo.adicionar(_rodada(), [_item("c1"), _item("c2")])
    for c in ("c1", "c2"):
        await _revisar_tudo(repo, rodada, c)
        await repo.gravar_decisao(
            DecisaoCaso(c, HASH, SituacaoCaso.APROVADO, Gravidade.CRITICO, None), ADMIN
        )
    d = await ConsultarEval(repo, _relogio()).rodada(rodada.id)
    assert d is not None and d.prontidao is not None
    assert d.prontidao.pronto is True


async def test_consultar_rodada_falhou_nao_tem_prontidao(repo: RepoFalso) -> None:
    rodada = repo.adicionar(_rodada(SituacaoRodada.FALHOU, custo="0"))
    d = await ConsultarEval(repo, _relogio()).rodada(rodada.id)
    assert d is not None and d.prontidao is None


async def test_consultar_rodada_inexistente(repo: RepoFalso) -> None:
    assert await ConsultarEval(repo, _relogio()).rodada(uuid4()) is None


async def test_consultar_item(repo: RepoFalso) -> None:
    rodada = repo.adicionar(
        _rodada(), [_item("c1", hash_="sha256:novo"), _item("fumaca_1", tipo="fumaca")]
    )
    await _revisar_tudo(repo, rodada, "c1")
    await repo.gravar_decisao(
        DecisaoCaso("c1", HASH, SituacaoCaso.APROVADO, Gravidade.CRITICO, None), ADMIN
    )
    consulta = ConsultarEval(repo, _relogio())

    d = await consulta.item(rodada.id, "c1")
    assert d is not None
    assert d.item.item_id == "c1"
    assert len(d.marcacoes) == 3
    assert d.decisao is not None
    assert d.situacao_curadoria is SituacaoCuradoria.PENDENTE_MUDOU

    fumaca = await consulta.item(rodada.id, "fumaca_1")
    assert fumaca is not None
    assert fumaca.decisao is None and fumaca.situacao_curadoria is None
    assert fumaca.marcacoes == ()

    assert await consulta.item(rodada.id, "nao_existe") is None
    assert await consulta.item(uuid4(), "c1") is None


# --- MarcarConcordancia -------------------------------------------------------------------------


def _entrada(
    tentativa: int = 1,
    alvo: AlvoMarcacao = AlvoMarcacao.CRITERIO,
    alvo_id: str = "k1",
    concorda: bool = True,
    comentario: str | None = None,
) -> MarcacaoEntrada:
    return MarcacaoEntrada(tentativa, alvo, alvo_id, concorda, comentario)


async def test_marcacao_recalcula_caso_e_rodada(repo: RepoFalso) -> None:
    rodada = repo.adicionar(_rodada(), [_item("c1"), _item("c2")])
    await repo.gravar_marcacoes(rodada.id, [_marca("c2", 1, AlvoMarcacao.CRITERIO, "k1")], ADMIN)
    caso = MarcarConcordancia(repo)

    r = await caso.executar(
        rodada.id,
        "c1",
        [
            _entrada(alvo_id="k1", concorda=True),
            _entrada(alvo_id="k2", concorda=False, comentario="  o juiz errou  "),
        ],
        OUTRO_ADMIN,
    )

    assert (r.caso.concordo, r.caso.discordo, r.caso.taxa) == (1, 1, Decimal("0.50"))
    assert (r.rodada.concordo, r.rodada.discordo, r.rodada.taxa) == (2, 1, Decimal("0.67"))
    gravadas = {
        (g.marcacao.item_id, g.marcacao.alvo_id): g for g in await repo.marcacoes(rodada.id)
    }
    assert gravadas[("c1", "k2")].admin_id == OUTRO_ADMIN
    assert gravadas[("c1", "k2")].marcacao.comentario == "o juiz errou"
    assert gravadas[("c1", "k1")].marcacao.comentario is None


async def test_marcacao_pode_ser_refeita(repo: RepoFalso) -> None:
    rodada = repo.adicionar(_rodada(), [_item("c1")])
    caso = MarcarConcordancia(repo)
    await caso.executar(rodada.id, "c1", [_entrada(concorda=False)], ADMIN)
    r = await caso.executar(rodada.id, "c1", [_entrada(concorda=True)], OUTRO_ADMIN)
    assert (r.caso.concordo, r.caso.discordo) == (1, 0)


async def test_checagem_fora_da_concordancia_mas_gravada(repo: RepoFalso) -> None:
    rodada = repo.adicionar(_rodada(), [_item("c1")])
    r = await MarcarConcordancia(repo).executar(
        rodada.id,
        "c1",
        [_entrada(alvo=AlvoMarcacao.CHECAGEM, alvo_id="preco", concorda=False)],
        ADMIN,
    )
    assert r.caso.taxa is None
    assert len(await repo.marcacoes(rodada.id)) == 1


async def test_concordo_com_tudo_aceita_checagem_nao_aplicavel(repo: RepoFalso) -> None:
    rodada = repo.adicionar(_rodada(), [_item("c1")])
    todos = [
        _entrada(alvo_id="k1"),
        _entrada(alvo_id="k2"),
        _entrada(alvo=AlvoMarcacao.CHECAGEM, alvo_id="preco"),
        _entrada(alvo=AlvoMarcacao.CHECAGEM, alvo_id="nao_aplica"),
    ]
    r = await MarcarConcordancia(repo).executar(
        rodada_id=rodada.id, item_id="c1", marcacoes=todos, admin_id=ADMIN
    )
    assert (r.caso.concordo, r.caso.taxa) == (2, Decimal("1.00"))


async def test_marcacao_na_fumaca_e_recusada(repo: RepoFalso) -> None:
    rodada = repo.adicionar(_rodada(), [_item("fumaca_1", tipo="fumaca")])
    with pytest.raises(MarcacaoInvalida) as erro:
        await MarcarConcordancia(repo).executar(rodada.id, "fumaca_1", [_entrada()], ADMIN)
    assert erro.value.motivo == "fumaca"
    assert await repo.marcacoes(rodada.id) == []


async def test_marcacao_de_tentativa_inexistente(repo: RepoFalso) -> None:
    rodada = repo.adicionar(_rodada(), [_item("c1")])
    with pytest.raises(MarcacaoInvalida) as erro:
        await MarcarConcordancia(repo).executar(rodada.id, "c1", [_entrada(tentativa=9)], ADMIN)
    assert erro.value.motivo == "tentativa_inexistente"


async def test_marcacao_de_alvo_inexistente(repo: RepoFalso) -> None:
    rodada = repo.adicionar(_rodada(), [_item("c1")])
    with pytest.raises(MarcacaoInvalida) as erro:
        await MarcarConcordancia(repo).executar(rodada.id, "c1", [_entrada(alvo_id="zzz")], ADMIN)
    assert erro.value.motivo == "alvo_inexistente"
    # o alvo de um tipo nao vale para o outro
    with pytest.raises(MarcacaoInvalida):
        await MarcarConcordancia(repo).executar(
            rodada.id, "c1", [_entrada(alvo=AlvoMarcacao.CHECAGEM, alvo_id="k1")], ADMIN
        )


async def test_marcacao_invalida_nao_grava_nada(repo: RepoFalso) -> None:
    rodada = repo.adicionar(_rodada(), [_item("c1")])
    with pytest.raises(MarcacaoInvalida):
        await MarcarConcordancia(repo).executar(
            rodada.id, "c1", [_entrada(alvo_id="k1"), _entrada(alvo_id="zzz")], ADMIN
        )
    assert await repo.marcacoes(rodada.id) == []


async def test_marcacao_em_rodada_ou_item_inexistente(repo: RepoFalso) -> None:
    rodada = repo.adicionar(_rodada(), [_item("c1")])
    with pytest.raises(RodadaNaoEncontrada):
        await MarcarConcordancia(repo).executar(uuid4(), "c1", [_entrada()], ADMIN)
    with pytest.raises(ItemNaoEncontrado):
        await MarcarConcordancia(repo).executar(rodada.id, "zzz", [_entrada()], ADMIN)


# --- DecidirCaso --------------------------------------------------------------------------------


async def test_decidir_caso_grava(repo: RepoFalso) -> None:
    rubrica = [
        CriterioRubrica("a", "  Oferece o aparelho  "),
        CriterioRubrica("b", "Pergunta a cor"),
    ]
    d = await DecidirCaso(repo).executar(
        ADMIN,
        "c1",
        caso_hash=HASH,
        situacao=SituacaoCaso.AJUSTAR,
        gravidade=Gravidade.DESEJAVEL,
        rubrica=rubrica,
        comentario="  trocar a rubrica  ",
    )
    assert d.rubrica == (CriterioRubrica("a", "Oferece o aparelho"), rubrica[1])
    assert d.comentario == "trocar a rubrica"
    assert (await repo.decisoes())["c1"] == d


async def test_decidir_caso_sem_rubrica_mantem_a_do_caso(repo: RepoFalso) -> None:
    d = await DecidirCaso(repo).executar(
        ADMIN, "c1", caso_hash=HASH, situacao=SituacaoCaso.APROVADO, gravidade=Gravidade.CRITICO
    )
    assert d.rubrica is None and d.comentario is None


@pytest.mark.parametrize(
    ("rubrica", "motivo"),
    [
        ([], "rubrica_vazia"),
        ([CriterioRubrica("a", "x"), CriterioRubrica("a", "y")], "id_repetido"),
        ([CriterioRubrica("a", "   ")], "criterio_sem_descricao"),
        ([CriterioRubrica(" ", "x")], "criterio_sem_descricao"),
    ],
)
async def test_decidir_caso_rubrica_invalida(
    repo: RepoFalso, rubrica: list[CriterioRubrica], motivo: str
) -> None:
    with pytest.raises(DecisaoInvalida) as erro:
        await DecidirCaso(repo).executar(
            ADMIN,
            "c1",
            caso_hash=HASH,
            situacao=SituacaoCaso.AJUSTAR,
            gravidade=Gravidade.CRITICO,
            rubrica=rubrica,
        )
    assert erro.value.motivo == motivo
    assert await repo.decisoes() == {}


# --- ExportarCuradoria --------------------------------------------------------------------------


async def test_exportar_formato_v1(repo: RepoFalso) -> None:
    concluida_em = datetime(2026, 12, 15, 12, 30, tzinfo=UTC)
    rodada = repo.adicionar(
        replace(_rodada(id_=uuid4()), concluida_em=concluida_em),
        [
            _item("c1", hash_="sha256:h1"),
            _item("c2", hash_="sha256:h2"),
            _item("c3", hash_="sha256:h3"),
            _item("c4", hash_="sha256:novo"),
            _item("fumaca_1", tipo="fumaca"),
        ],
    )
    await repo.gravar_marcacoes(
        rodada.id,
        [
            _marca("c1", 1, AlvoMarcacao.CRITERIO, "k1", True),
            _marca("c1", 1, AlvoMarcacao.CRITERIO, "k2", True),
            _marca("c2", 2, AlvoMarcacao.CRITERIO, "k1", False),
        ],
        ADMIN,
    )
    rubrica = (CriterioRubrica("novo", "Criterio novo"),)
    await repo.gravar_decisao(
        DecisaoCaso("c1", "sha256:h1", SituacaoCaso.APROVADO, Gravidade.CRITICO, None), ADMIN
    )
    await repo.gravar_decisao(
        DecisaoCaso("c2", "sha256:h2", SituacaoCaso.AJUSTAR, Gravidade.DESEJAVEL, rubrica, "mudar"),
        ADMIN,
    )
    await repo.gravar_decisao(
        DecisaoCaso("c4", "sha256:velho", SituacaoCaso.APROVADO, Gravidade.CRITICO, None), ADMIN
    )

    arquivo = await ExportarCuradoria(repo, _relogio()).executar()

    assert arquivo["versao"] == 1
    assert arquivo["exportado_em"] == "2026-12-15T10:00:00-03:00"
    assert arquivo["rodada"] == {
        "id": str(rodada.id),
        "concluida_em": "2026-12-15T09:30:00-03:00",
        "modelos": {"agente": "gpt-6-luna", "juiz": "gpt-6-luna"},
    }
    assert arquivo["concordancia"] == {"concordo": 2, "discordo": 1, "taxa": "0.67"}
    casos = {c["id"]: c for c in arquivo["casos"]}
    assert list(casos) == ["c1", "c2", "c3", "c4"]
    assert casos["c1"] == {
        "id": "c1",
        "hash": "sha256:h1",
        "situacao": "aprovado",
        "gravidade": "critico",
        "rubrica": None,
        "comentario": None,
        "discordancias": [],
    }
    assert casos["c2"]["situacao"] == "ajustar"
    assert casos["c2"]["gravidade"] == "desejavel"
    assert casos["c2"]["rubrica"] == [{"id": "novo", "descricao": "Criterio novo"}]
    assert casos["c2"]["comentario"] == "mudar"
    assert casos["c2"]["discordancias"] == [
        {"tentativa": 2, "alvo": "criterio", "alvo_id": "k1", "comentario": None}
    ]
    # sem decisao, ou com decisao de outro conteudo: pendente, com a gravidade do caso
    assert casos["c3"]["situacao"] == "pendente"
    assert casos["c3"]["gravidade"] == "critico"
    assert casos["c4"]["situacao"] == "pendente"
    assert casos["c4"]["hash"] == "sha256:novo"
    assert casos["c4"]["rubrica"] is None


async def test_exportar_leva_discordancias_de_checagem(repo: RepoFalso) -> None:
    rodada = repo.adicionar(_rodada(), [_item("c1")])
    await repo.gravar_marcacoes(
        rodada.id,
        [
            Marcacao("c1", 1, AlvoMarcacao.CHECAGEM, "preco", False, "a checagem esta errada"),
            Marcacao("c1", 1, AlvoMarcacao.CRITERIO, "k1", True, None),
        ],
        ADMIN,
    )
    arquivo = await ExportarCuradoria(repo, _relogio()).executar()
    assert arquivo["casos"][0]["discordancias"] == [
        {
            "tentativa": 1,
            "alvo": "checagem",
            "alvo_id": "preco",
            "comentario": "a checagem esta errada",
        }
    ]
    # a discordancia na checagem nao entra na concordancia do juiz
    assert arquivo["concordancia"] == {"concordo": 1, "discordo": 0, "taxa": "1.00"}


async def test_exportar_sem_nenhuma_decisao_deixa_tudo_pendente(repo: RepoFalso) -> None:
    repo.adicionar(_rodada(), [_item("c1"), _item("c2")])
    arquivo = await ExportarCuradoria(repo, _relogio()).executar()
    assert [c["situacao"] for c in arquivo["casos"]] == ["pendente", "pendente"]
    assert arquivo["concordancia"] == {"concordo": 0, "discordo": 0, "taxa": None}


async def test_exportar_sem_rodada_concluida(repo: RepoFalso) -> None:
    repo.adicionar(_rodada(SituacaoRodada.FALHOU, custo="0"))
    arquivo = await ExportarCuradoria(repo, _relogio()).executar()
    assert arquivo["versao"] == 1
    assert arquivo["rodada"] is None
    assert arquivo["casos"] == []


# --- rodada perdida na fila (job sumiu do Redis) ---------------------------------------------


async def test_marcar_interrompidas_libera_rodada_perdida_na_fila(repo: RepoFalso) -> None:
    """Sem job no Redis, a rodada `na_fila` nunca roda e o indice unico travaria o botao."""
    perdida = repo.adicionar(
        _rodada(SituacaoRodada.NA_FILA, custo="0", criada_em=AGORA - timedelta(minutes=11))
    )
    recente = repo.adicionar(
        _rodada(SituacaoRodada.NA_FILA, custo="0", criada_em=AGORA - timedelta(minutes=5))
    )

    assert await MarcarInterrompidas(repo, _relogio()).executar() == 1

    r = await repo.rodada(perdida.id)
    assert r is not None
    assert (r.situacao, r.motivo, r.conta_no_limite) == (
        SituacaoRodada.FALHOU,
        "perdida na fila",
        False,
    )
    assert (await repo.rodada(recente.id)) == recente


async def test_pedir_rodada_libera_rodada_perdida_na_fila(repo: RepoFalso) -> None:
    perdida = repo.adicionar(
        _rodada(SituacaoRodada.NA_FILA, custo="0", criada_em=AGORA - timedelta(minutes=11))
    )
    fila = FilaFalsa()

    nova = await PedirRodada(repo, fila, _relogio()).executar(ADMIN)

    velha = await repo.rodada(perdida.id)
    assert velha is not None and velha.situacao is SituacaoRodada.FALHOU
    assert fila.enfileiradas == [nova.id]


async def test_pedir_rodada_com_rodada_recente_na_fila_recusa(repo: RepoFalso) -> None:
    repo.adicionar(
        _rodada(SituacaoRodada.NA_FILA, custo="0", criada_em=AGORA - timedelta(minutes=5))
    )
    with pytest.raises(RodadaRecusada):
        await PedirRodada(repo, FilaFalsa(), _relogio()).executar(ADMIN)


# --- rodada cancelada pelo timeout do job (EQ-252) --------------------------------------------


async def test_executar_rodada_cancelada_pelo_timeout_vira_falhou_e_relanca(
    repo: RepoFalso,
) -> None:
    """O arq cancela o job no timeout (`asyncio.CancelledError`, que nao e `Exception`): sem
    tratar, a rodada ficava `rodando` e o indice unico travava o botao ate o worker reiniciar."""
    rodada = repo.adicionar(_rodada(SituacaoRodada.NA_FILA, custo="0"))
    relogio = _relogio()
    executor = _ExecutorCancelado(
        relogio, rodou_por=TIMEOUT_JOB_RODADA, itens=[_item("c1", custo="0.04")]
    )

    with pytest.raises(asyncio.CancelledError):
        await ExecutarRodada(repo, executor, relogio).executar(rodada.id)

    final = await repo.rodada(rodada.id)
    assert final is not None
    assert (final.situacao, final.motivo) == (SituacaoRodada.FALHOU, "tempo esgotado")
    assert final.custo_usd == Decimal("0.04")
    assert final.conta_no_limite is True


async def test_executar_rodada_cancelada_pelo_desligamento_vira_interrompida(
    repo: RepoFalso,
) -> None:
    """No deploy o systemd manda SIGTERM e o arq cancela os jobs: a rodada de poucos minutos e
    `interrompida` (PRD 036, casos de borda), nao `tempo esgotado`."""
    rodada = repo.adicionar(_rodada(SituacaoRodada.NA_FILA, custo="0"))
    relogio = _relogio()
    executor = _ExecutorCancelado(relogio, rodou_por=timedelta(minutes=5))

    with pytest.raises(asyncio.CancelledError):
        await ExecutarRodada(repo, executor, relogio).executar(rodada.id)

    final = await repo.rodada(rodada.id)
    assert final is not None
    assert (final.situacao, final.motivo, final.conta_no_limite) == (
        SituacaoRodada.FALHOU,
        "interrompida",
        False,
    )


class _ExecutorCancelado(ExecutorFalso):
    """Roda os itens, deixa o tempo passar e e cancelado (como o arq faz)."""

    def __init__(
        self, relogio: RelogioParedeFalso, *, rodou_por: timedelta, itens: Sequence[ItemEval] = ()
    ) -> None:
        super().__init__(itens, erro=asyncio.CancelledError())
        self._relogio = relogio
        self._rodou_por = rodou_por

    async def executar(
        self,
        teto_usd: Decimal,
        ao_concluir_item: Callable[[ItemEval], Awaitable[None]],
        ao_planejar: Callable[[int], Awaitable[None]] | None = None,
    ) -> ResumoExecucao:
        self._relogio.avancar(self._rodou_por.total_seconds())
        return await super().executar(teto_usd, ao_concluir_item, ao_planejar)


async def test_pedir_rodada_libera_rodada_rodando_alem_do_timeout(repo: RepoFalso) -> None:
    """Rede de seguranca se o worker morrer sem tratar o cancelamento (SIGKILL)."""
    presa = repo.adicionar(
        replace(
            _rodada(SituacaoRodada.RODANDO, custo="0.10"),
            iniciada_em=AGORA - timedelta(minutes=70),
        )
    )
    fila = FilaFalsa()

    nova = await PedirRodada(repo, fila, _relogio()).executar(ADMIN)

    velha = await repo.rodada(presa.id)
    assert velha is not None
    assert (velha.situacao, velha.motivo, velha.conta_no_limite) == (
        SituacaoRodada.FALHOU,
        "tempo esgotado",
        True,
    )
    assert fila.enfileiradas == [nova.id]


async def test_pedir_rodada_com_rodada_rodando_dentro_do_tempo_recusa(repo: RepoFalso) -> None:
    repo.adicionar(
        replace(
            _rodada(SituacaoRodada.RODANDO, custo="0.10"),
            iniciada_em=AGORA - timedelta(minutes=30),
        )
    )
    with pytest.raises(RodadaRecusada):
        await PedirRodada(repo, FilaFalsa(), _relogio()).executar(ADMIN)
