"""Ganchos do turno do agente: tipos e a ORDEM FIXA em que os modulos rodam.

| Gancho | Ordem | Modulo (dono) |
|---|---|---|
| antes do LLM | 1 | `midia_nao_suportada` (spec 031) |
| | 2 | `guarda` (#99) |
| | 3 | `pedido_atendente` (#98) |
| | 4 | `registro` (#100) |
| | 5 | `pedidos_preco` (#105) |
| | 6 | `perguntas.antes` (#107) |
| | 7 | `desconto_pedido` (spec 028) |
| | 8 | `repeticao.antes` (spec 010) |
| | 9 | `ameaca` (spec 024) |
| depois do texto | 1 | `falha_consulta` (spec 029) |
| | 2 | `preco_pedido` (PRD 008) |
| | 3 | `ameaca` (spec 024) |
| | 4 | `cor_mais_barata` (spec 023) |
| | 5 | `troca_presumida` (caso real 2026-12-02) |
| | 6 | `repeticao.depois` (spec 010) |
| | 7 | `retorno` (#222) |
| | 8 | `pergunta_final` (spec 016) |
| | 9 | `validacao_saida` (#102) |
| fim da rodada (garantia) | - | `invariante` (#98) |
| fim da rodada (observador) | - | `rastro` (#108) |

Spec 017 (T3): antes dos ganchos `depois`, o laco roda os `verificadores` (`preco_pedido.falta`,
`ameaca.falta`, `desconto_pedido.falta`, `cor_mais_barata.falta`, `pergunta_final.falta`,
`uma_pergunta.falta` (spec 037)); se o texto da IA falhar, ela reescreve uma vez, e so entao os
ganchos colam a frase pronta (fallback). Spec 037: os verificadores veem o texto antes do corte da
2a pergunta (`_limpar` do laco); o corte (`texto_resposta.uma_pergunta`) segue como rede na versao
que sai, depois da reescrita.

Spec 017: elogio da escolha, apresentacao, lista de opcoes e linha do FAQ sairam do codigo (os
ganchos `aprovacao`, `apresentacao` e `perguntas.depois`): estilo e da IA, pelo prompt.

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
    Verificador,
)


@dataclass(frozen=True, slots=True)
class GanchosTurno:
    antes: tuple[ProcessadorEntrada, ...] = ()
    depois: tuple[ProcessadorSaida, ...] = ()
    garantia: GarantiaSaida | None = None
    observador: ObservadorRodada | None = None
    verificadores: tuple[Verificador, ...] = ()
    """Conferem o texto final da IA antes dos ganchos `depois`; falhou = uma reescrita pedida."""


def ganchos_padrao(*, observador: ObservadorRodada | None = None) -> GanchosTurno:
    """Os ganchos na ordem fixa. `observador` troca o do rastro (a composicao injeta o de SQL)."""
    # import tardio: os modulos importam os tipos deste pacote
    from app.application.agente.turno import (
        ameaca,
        cor_mais_barata,
        desconto_pedido,
        falha_consulta,
        guarda,
        invariante,
        midia_nao_suportada,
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
        uma_pergunta,
        validacao_saida,
    )

    return GanchosTurno(
        antes=(
            midia_nao_suportada.processar,
            guarda.processar,
            pedido_atendente.processar,
            registro.processar,
            pedidos_preco.processar,
            perguntas.antes,
            desconto_pedido.antes,
            repeticao.antes,
            ameaca.antes,
        ),
        depois=(
            falha_consulta.processar,
            preco_pedido.processar,
            ameaca.processar,
            cor_mais_barata.processar,
            troca_presumida.processar,
            repeticao.depois,
            retorno.processar,
            pergunta_final.processar,
            validacao_saida.processar,
        ),
        garantia=invariante.garantir,
        observador=observador or rastro.observar,
        verificadores=(
            preco_pedido.falta,
            ameaca.falta,
            desconto_pedido.falta,
            cor_mais_barata.falta,
            pergunta_final.falta,
            uma_pergunta.falta,
        ),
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
    "Verificador",
    "ganchos_padrao",
]
