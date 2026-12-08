"""Ganchos do turno do agente: tipos e a ORDEM FIXA em que os modulos rodam.

| Gancho | Ordem | Modulo (dono) |
|---|---|---|
| antes do LLM | 1 | `guarda` (#99) |
| | 2 | `pedido_atendente` (#98) |
| | 3 | `registro` (#100) |
| | 4 | `pedidos_preco` (#105) |
| | 5 | `perguntas.antes` (#107) |
| | 6 | `repeticao.antes` (spec 010) |
| depois do texto | 1 | `preco_pedido` (PRD 008) |
| | 2 | `perguntas.depois` (#107) |
| | 3 | `aprovacao` (#111) |
| | 4 | `troca_presumida` (caso real 2026-12-02) |
| | 5 | `apresentacao` (#111) |
| | 6 | `repeticao.depois` (spec 010) |
| | 7 | `retorno` (#222) |
| | 8 | `pergunta_final` (spec 016) |
| | 9 | `validacao_saida` (#102) |
| fim da rodada (garantia) | - | `invariante` (#98) |
| fim da rodada (observador) | - | `rastro` (#108) |

Cada modulo comeca no-op. O `ProcessarConversa` roda os ganchos; um gancho que levanta excecao so
vira log e nao derruba a rodada.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.agente.turno.tipos import (
    ContextoTurno,
    Eventos,
    GarantiaSaida,
    ObservadorRodada,
    ProcessadorEntrada,
    ProcessadorSaida,
    ResultadoEntrada,
    ResumoRodada,
    SaidaProcessada,
)


@dataclass(frozen=True, slots=True)
class GanchosTurno:
    antes: tuple[ProcessadorEntrada, ...] = ()
    depois: tuple[ProcessadorSaida, ...] = ()
    garantia: GarantiaSaida | None = None
    observador: ObservadorRodada | None = None


def ganchos_padrao(*, observador: ObservadorRodada | None = None) -> GanchosTurno:
    """Os ganchos na ordem fixa. `observador` troca o do rastro (a composicao injeta o de SQL)."""
    # import tardio: os modulos importam os tipos deste pacote
    from app.application.agente.turno import (
        apresentacao,
        aprovacao,
        guarda,
        invariante,
        pedido_atendente,
        pedidos_preco,
        pergunta_final,
        perguntas,
        preco_pedido,
        rastro,
        registro,
        repeticao,
        retorno,
        troca_presumida,
        validacao_saida,
    )

    return GanchosTurno(
        antes=(
            guarda.processar,
            pedido_atendente.processar,
            registro.processar,
            pedidos_preco.processar,
            perguntas.antes,
            repeticao.antes,
        ),
        depois=(
            preco_pedido.processar,
            perguntas.depois,
            aprovacao.processar,
            troca_presumida.processar,
            apresentacao.processar,
            repeticao.depois,
            retorno.processar,
            pergunta_final.processar,
            validacao_saida.processar,
        ),
        garantia=invariante.garantir,
        observador=observador or rastro.observar,
    )


__all__ = [
    "ContextoTurno",
    "Eventos",
    "GanchosTurno",
    "GarantiaSaida",
    "ObservadorRodada",
    "ProcessadorEntrada",
    "ProcessadorSaida",
    "ResultadoEntrada",
    "ResumoRodada",
    "SaidaProcessada",
    "ganchos_padrao",
]
