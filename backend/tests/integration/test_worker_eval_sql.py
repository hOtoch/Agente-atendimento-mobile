"""Job da rodada do eval contra Postgres real: o andamento aparece em outra sessao (EQ-244)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.adapters.outbound.auth.usuarios import RepositorioUsuariosSql
from app.adapters.outbound.db.eval_curadoria import RepositorioEvalSql
from app.application.eval_curadoria import ItemEval, ResumoExecucao
from app.domain.eval_curadoria import SituacaoRodada
from app.infra import composicao
from tests.integration.conftest import aplicar_migrations

pytestmark = pytest.mark.integration


def _item(item_id: str) -> ItemEval:
    return ItemEval(
        item_id=item_id,
        tipo="caso",
        titulo=f"Titulo {item_id}",
        caso_hash="sha256:abc",
        gravidade="critico",
        situacao="aprovado",
        taxa=Decimal("1"),
        caso={"historico": []},
        tentativas=[{"tentativa": 1}],
        aprovado=True,
        custo_usd=Decimal("0.10"),
    )


class ExecutorQueGravaDois:
    """Grava dois itens e, entre eles, confere de OUTRA sessao o que ja esta visivel."""

    def __init__(self, ver_de_fora: Callable[[], Awaitable[dict[str, Any]]]) -> None:
        self._ver = ver_de_fora
        self.visto_apos_o_primeiro: dict[str, Any] = {}

    async def executar(
        self,
        teto_usd: Decimal,
        ao_concluir_item: Callable[[ItemEval], Awaitable[None]],
        ao_planejar: Callable[[int], Awaitable[None]] | None = None,
    ) -> ResumoExecucao:
        if ao_planejar is not None:
            await ao_planejar(2)
        await ao_concluir_item(_item("caso_a"))
        self.visto_apos_o_primeiro = await self._ver()
        await ao_concluir_item(_item("caso_b"))
        return ResumoExecucao(custo_usd=Decimal("0.20"), modelos={"agente": "m"})


async def test_andamento_visivel_em_outra_sessao_durante_a_execucao(db_url: str) -> None:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as s:
            adm = await RepositorioUsuariosSql(s).criar_admin("equipe@x.com", "h")
            rodada = await RepositorioEvalSql(s).criar_rodada(adm.id, None)
            await s.commit()

        async def ver_de_fora() -> dict[str, Any]:
            async with factory() as outra:
                repo = RepositorioEvalSql(outra)
                atual = await repo.rodada(rodada.id)
                assert atual is not None
                return {
                    "situacao": atual.situacao,
                    "concluidos": atual.itens_concluidos,
                    "total": atual.total_itens,
                    "itens": [i.item_id for i in await repo.itens(rodada.id)],
                }

        executor = ExecutorQueGravaDois(ver_de_fora)
        executar = composicao.criar_executar_rodada_eval(factory, executor=executor)
        await executar(rodada.id)

        assert executor.visto_apos_o_primeiro == {
            "situacao": SituacaoRodada.RODANDO,
            "concluidos": 1,
            "total": 2,
            "itens": ["caso_a"],
        }
        async with factory() as s:
            final = await RepositorioEvalSql(s).rodada(rodada.id)
        assert final is not None
        assert final.situacao is SituacaoRodada.CONCLUIDA
        assert final.itens_concluidos == 2 and final.custo_usd == Decimal("0.20")
    finally:
        await engine.dispose()


async def test_marcar_interrompidas_comita_a_falha(db_url: str) -> None:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as s:
            adm = await RepositorioUsuariosSql(s).criar_admin("equipe@x.com", "h")
            repo = RepositorioEvalSql(s)
            rodada = await repo.criar_rodada(adm.id, 5)
            await repo.atualizar_rodada(rodada.id, situacao=SituacaoRodada.RODANDO)
            await s.commit()

        marcadas = await composicao.criar_marcador_de_interrompidas(factory)()

        assert marcadas == 1
        async with factory() as s:
            lida = await RepositorioEvalSql(s).rodada(rodada.id)
        assert lida is not None
        assert lida.situacao is SituacaoRodada.FALHOU and lida.motivo == "interrompida"
        assert lida.concluida_em is not None
    finally:
        await engine.dispose()
