"""Estimativa de custo antes de gastar: tokens pelo tamanho do historico de cada caso."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

from app.application.agente.transcricao import serializar_mensagem
from app.application.llm import BlocoTexto, MensagemLLM
from evals.cenarios import CENARIOS
from evals.passo.caso import Gravidade
from evals.passo.estimativa import (
    estimar_caso,
    estimar_controle,
    estimar_fumaca,
    estimar_rodada,
    tokens_do_texto,
)
from evals.passo.fumaca import cenarios_da_fumaca

from ._apoio import caso_basico

SONNET, HAIKU = "claude-sonnet-5-5", "claude-haiku-5-5"


def _caso_com_historico_grande() -> object:
    longo = "x" * 30_000
    extra = tuple(
        serializar_mensagem(MensagemLLM("assistant", [BlocoTexto(longo)])) for _ in range(2)
    )
    base = caso_basico()
    return replace(base, historico=base.historico + extra)


def test_historico_maior_custa_mais() -> None:
    pequeno = estimar_caso(caso_basico(), SONNET, HAIKU)
    grande = estimar_caso(_caso_com_historico_grande(), SONNET, HAIKU)  # type: ignore[arg-type]
    assert grande.agente > pequeno.agente


def test_juiz_so_entra_quando_ha_rubrica() -> None:
    from evals.juiz import Criterio

    sem = estimar_caso(caso_basico(), SONNET, HAIKU)
    com = estimar_caso(caso_basico(rubrica=(Criterio("a", "b"),)), SONNET, HAIKU)
    assert sem.juiz == 0 and com.juiz > 0
    assert com.agente == sem.agente


def test_rodada_soma_repeticoes_do_passo_e_da_fumaca() -> None:
    casos = [caso_basico(), caso_basico(id="outro", gravidade=Gravidade.CRITICO)]
    cenarios = cenarios_da_fumaca()
    comuns = dict(modelo=SONNET, modelo_cliente=HAIKU, modelo_juiz=HAIKU)
    k3 = estimar_rodada(casos, cenarios, repeticoes=3, repeticoes_fumaca=3, **comuns)
    k1 = estimar_rodada(casos, cenarios, repeticoes=3, repeticoes_fumaca=1, **comuns)
    sem = estimar_rodada(casos, (), repeticoes=3, repeticoes_fumaca=3, **comuns)
    por_passo = estimar_caso(caso_basico(), SONNET, HAIKU)
    por_fumaca = sum((estimar_fumaca(c, SONNET, HAIKU).total for c in cenarios), Decimal(0))
    assert sem.total == por_passo.total * 6
    assert k1.total == sem.total + por_fumaca
    assert k3.total == sem.total + por_fumaca * 3
    assert k3.total > k1.total


def test_controle_negativo_tem_custo() -> None:
    assert estimar_controle(HAIKU) > 0


def test_tokens_do_texto_cresce_com_o_tamanho() -> None:
    assert tokens_do_texto("a" * 3_000) > tokens_do_texto("a" * 300) > 0


def test_fumaca_usa_os_turnos_maximos_do_cenario() -> None:
    c = CENARIOS[0]
    curto = estimar_fumaca(replace(c, max_turnos=3), SONNET, HAIKU)
    longo = estimar_fumaca(replace(c, max_turnos=12), SONNET, HAIKU)
    assert longo.total == curto.total * 4
