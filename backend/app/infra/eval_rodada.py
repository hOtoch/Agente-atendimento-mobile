"""`ExecutorEvalPasso`: a rodada do botao "Rodar eval" do admin (spec 036), executada no worker.

E o mesmo eval do CLI e do CD (`python -m evals.passo --modo real`): os casos de passo (sem os
arquivados no `curadoria.json`) e as 5 conversas da fumaca, 3 tentativas cada, com os modelos de
producao (`LLM_MODEL`/`LLM_FALLBACK_MODEL`), LLM real e teto de custo. Cada caso que termina vira
um `ItemEval` (formato do `item_para_dict`) entregue ao callback da aplicacao, que o grava.

O `evals` so e importado dentro do metodo, como no `teste_perfil.py`: a API nao carrega os casos.
Excecao inesperada sobe para o `ExecutarRodada`, que marca a rodada como falha.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any

from app.application.eval_curadoria import ItemEval, ResumoExecucao
from app.application.llm import LLMPort
from app.domain.precos import PRECOS

if TYPE_CHECKING:
    from evals.modelos import Cenario
    from evals.passo.caso import CasoPasso

FabricaLLM = Callable[[str], LLMPort]

REPETICOES = 3


def _decimal(valor: Any) -> Decimal | None:
    return None if valor is None else Decimal(str(valor))


def _custo_do_item(dados: dict[str, Any]) -> Decimal:
    return sum(
        (Decimal(str(t.get("custo_total_usd") or 0)) for t in dados["tentativas"]), Decimal(0)
    )


def _para_item_eval(dados: dict[str, Any]) -> ItemEval:
    return ItemEval(
        item_id=dados["item_id"],
        tipo=dados["tipo"],
        titulo=dados["titulo"],
        caso_hash=dados["caso_hash"],
        gravidade=dados["gravidade"],
        situacao=dados["situacao"],
        taxa=_decimal(dados["taxa"]),
        caso=dados["caso"],
        tentativas=dados["tentativas"],
        aprovado=bool(dados["aprovado"]),
        custo_usd=_custo_do_item(dados),
    )


class ExecutorEvalPasso:
    """Implementa `ExecutorEval`. `fabrica_llm`, `resolver_modelos`, `casos`, `pasta_casos` e
    `cenarios_fumaca` existem para os testes trocarem a LLM e os casos por falsos; o padrao e o do
    CD (`fabrica_real`, `resolver_modelos(None, None, None)`, os casos do repositorio sem os
    arquivados e as 5 conversas da fumaca)."""

    def __init__(
        self,
        fabrica_llm: FabricaLLM | None = None,
        *,
        resolver_modelos: Callable[[], tuple[str, str, str]] | None = None,
        casos: Sequence[CasoPasso] | None = None,
        pasta_casos: Path | None = None,
        cenarios_fumaca: Sequence[Cenario] | None = None,
        repeticoes: int = REPETICOES,
    ) -> None:
        self._fabrica = fabrica_llm
        self._resolver = resolver_modelos
        self._casos = casos
        self._pasta_casos = pasta_casos
        self._cenarios = cenarios_fumaca
        self._repeticoes = repeticoes

    async def executar(
        self,
        teto_usd: Decimal,
        ao_concluir_item: Callable[[ItemEval], Awaitable[None]],
        ao_planejar: Callable[[int], Awaitable[None]] | None = None,
    ) -> ResumoExecucao:
        from evals.passo.caso import PASTA_CASOS, carregar_casos
        from evals.passo.estimativa import planejar
        from evals.passo.fumaca import cenarios_da_fumaca
        from evals.passo.llm import ChaveAusente
        from evals.passo.relatorio import item_para_dict
        from evals.passo.runner import (
            ResultadoItem,
            fabrica_real,
            resolver_modelos,
            rodar_rodada,
            rubrica_do_caso,
        )

        modelos = (
            self._resolver() if self._resolver is not None else resolver_modelos(None, None, None)
        )
        modelo, cliente, juiz = modelos
        nomes = {"agente": modelo, "cliente": cliente, "juiz": juiz}

        def falha(motivo: str) -> ResumoExecucao:
            return ResumoExecucao(custo_usd=Decimal(0), modelos=nomes, falha=motivo)

        sem_preco = [m for m in dict.fromkeys(modelos) if m not in PRECOS]
        if sem_preco:
            return falha(
                "modelo sem preço cadastrado em app/domain/precos.py: " + ", ".join(sem_preco)
            )

        casos = (
            list(self._casos)
            if self._casos is not None
            else list(carregar_casos(self._pasta_casos or PASTA_CASOS))
        )
        fumaca = tuple(
            self._cenarios if self._cenarios is not None else cenarios_da_fumaca(modo_falso=False)
        )
        plano = planejar(
            casos,
            fumaca,
            modelo=modelo,
            modelo_cliente=cliente,
            modelo_juiz=juiz,
            repeticoes=self._repeticoes,
            teto=teto_usd,
        )
        if not plano.cabe:
            return falha(
                f"estimativa de custo (US$ {plano.estimativa.total:.4f}) acima do teto "
                f"(US$ {teto_usd}): nada foi executado"
            )
        avisos: list[str] = []
        if plano.fumaca_reduzida:
            avisos.append("a fumaça rodou com 1 tentativa (a estimativa completa passava do teto)")

        fabrica = self._fabrica or fabrica_real
        try:
            llm_agente = fabrica(modelo)
            llm_cliente = fabrica(cliente) if fumaca else None
            llm_juiz = fabrica(juiz) if any(rubrica_do_caso(c, None) for c in casos) else None
        except ChaveAusente as exc:
            return falha(str(exc))

        if ao_planejar is not None:
            await ao_planejar(len(casos) + len(fumaca))

        por_id = {c.id: c for c in casos}

        async def concluir(item: ResultadoItem) -> None:
            dados = item_para_dict(item, por_id.get(item.id))
            await ao_concluir_item(_para_item_eval(dados))

        rodada = await rodar_rodada(
            casos,
            fumaca,
            repeticoes=self._repeticoes,
            repeticoes_fumaca=plano.repeticoes_fumaca,
            llm_agente=llm_agente,
            llm_cliente=llm_cliente,
            llm_juiz=llm_juiz,
            teto_usd=teto_usd,
            ao_concluir_item=concluir,
        )
        parcial = (
            f"teto de custo atingido (US$ {rodada.gasto:.4f} de US$ {teto_usd}): "
            "sobraram tentativas sem rodar"
            if rodada.teto_atingido
            else None
        )
        return ResumoExecucao(
            custo_usd=rodada.gasto,
            modelos=nomes,
            avisos=(*avisos, *rodada.avisos),
            parcial=parcial,
        )
