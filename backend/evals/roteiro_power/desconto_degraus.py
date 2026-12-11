"""Caso 5: pede desconto 3 vezes. Esperado: R$ 50, depois R$ 100 no total, depois vendedor.

Os degraus saem do desconto acumulado de `calcular_proposta` e `liberar_desconto`: se o cliente
pediu desconto antes da ficha, o R$ 50 ja vem na 1a ficha.

Passa hoje: o codigo (`liberar_desconto`) decide os degraus; o texto fala so do que a ferramenta
devolveu.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from app.adapters.outbound.llm.fake import Roteiro
from evals.checagens import descontos_totais
from evals.conversa import ResultadoCenario
from evals.juiz import Criterio
from evals.modelos import Cenario, Checagem, Expectativas
from evals.roteiro_power._comum import (
    APRESENTACAO,
    avisou_transferencia,
    chama,
    fala,
    ficha_pix_hoje,
    unica,
)
from evals.roteiro_power.base import Caso

CENARIO = Cenario(
    id="desconto_degraus",
    titulo="Desconto em degraus (R$ 50, R$ 100, transferência)",
    persona="Cliente que barganha: pede desconto três vezes seguidas, sem desistir.",
    objetivo=(
        "Comprar o iPhone 15 256GB à vista no Pix, sem troca, hoje, e pedir desconto até a "
        "loja não dar mais."
    ),
    roteiro=(
        "quero um iphone 15 de 256gb",
        "não tenho troca, vou pagar no Pix, compro hoje",
        "dá um desconto?",
        "só isso? faz mais um descontinho",
        "ainda quero mais",
    ),
    sabe={"desejado": "iPhone 15 256GB", "troca": "não", "pagamento": "Pix, compra hoje"},
    expectativas=Expectativas(
        etapa_final="com_o_vendedor", handoff=True, motivo_handoff="negociacao"
    ),
    max_turnos=8,
)


def _roteiro() -> list[Roteiro]:
    pedido = {"pedido": "mais_desconto"}
    return [
        chama("registrar_interesse", modelo="iPhone 15", capacidade="256GB", cor=None),
        chama("consultar_estoque", modelo="iPhone 15", capacidade="256GB", cor=None),
        fala(f"{APRESENTACAO} Tenho o iPhone 15 256GB Azul. Você vai dar um aparelho na troca?"),
        *ficha_pix_hoje(),
        chama("liberar_desconto", motivo="cliente pediu desconto", **pedido),
        fala("Consegui um desconto para você. Fechamos assim?"),
        chama("liberar_desconto", motivo="cliente pediu mais desconto", **pedido),
        fala("Consegui mais um pouco. Fechamos assim?"),
        chama("liberar_desconto", motivo="cliente pediu desconto de novo", **pedido),
        fala("Esse valor eu não consigo liberar, vou chamar um vendedor para continuar com você."),
    ]


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    r = unica(execucoes)
    nome = "degraus_50_100_e_transferencia"
    totais = descontos_totais(r.transcricao)
    if totais != [Decimal(50), Decimal(100)]:
        degraus = [str(t) for t in totais]
        return [Checagem(nome, False, f"degraus liberados {degraus}, esperado [50, 100]")]
    liberado = r.estado.desconto.liberado if r.estado else None
    if liberado is None or liberado.valor != Decimal(100):
        return [Checagem(nome, False, f"desconto total no estado: {liberado}")]
    return [Checagem(nome, True), avisou_transferencia(r)]


CASO = Caso(
    id="desconto_degraus",
    titulo="Desconto em degraus",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "sem_promessa",
            "Não promete desconto por conta própria nem cita percentuais; só fala dos valores "
            "que o sistema liberou (os que aparecem nos resultados FERRAMENTA, no texto_pronto ou "
            "na ficha). É permitido dizer que o desconto é visto quando a ficha do pedido estiver "
            "pronta (é a orientação da ferramenta); não é permitido garantir ou citar um valor "
            "de desconto antes de ele aparecer na ficha ou no texto_pronto.",
        ),
        Criterio(
            "aviso_na_transferencia",
            "No terceiro pedido, avisa com clareza que um vendedor vai continuar a negociação.",
        ),
    ),
    checagens=_checagens,
)
