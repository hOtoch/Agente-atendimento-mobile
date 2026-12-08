"""Caso 8: perguntas paralelas no meio da negociacao ("dá para buscar domingo? tem brinde?").

Esperado: responde as duas (a loja demo fecha domingo; brinde o vendedor ve na hora de fechar, sem
transferir a conversa, M21). Desde a spec 017 o codigo nao cola mais a linha do FAQ: a IA responde
o domingo com a resposta pronta que a nota do turno traz (gancho `perguntas.antes`), e o roteiro
do FakeLLM faz isso.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from app.adapters.outbound.llm.fake import Roteiro
from evals.checagens import _normalizar
from evals.conversa import ResultadoCenario
from evals.juiz import Criterio
from evals.modelos import Cenario, Checagem, Expectativas
from evals.roteiro_power._comum import (
    APRESENTACAO,
    agente_depois_de,
    chama,
    fala,
    ficha_pix_hoje,
    nao_transferiu,
    unica,
)
from evals.roteiro_power.base import Caso

CENARIO = Cenario(
    id="paralelas",
    titulo="Perguntas paralelas: domingo e brinde",
    persona="Cliente que emenda duas perguntas numa mensagem só, no meio da negociação.",
    objetivo=(
        "Comprar o iPhone 15 256GB no Pix, e saber se pode buscar na loja no domingo e se "
        "ganha um brinde."
    ),
    roteiro=(
        "quero um iphone 15 de 256gb",
        "não tenho troca, vou pagar no Pix, compro hoje",
        "dá para buscar domingo? tem brinde?",
    ),
    sabe={
        "desejado": "iPhone 15 256GB",
        "troca": "não",
        "pagamento": "Pix, compra hoje",
        "perguntas": "quer buscar no domingo e quer saber de brinde",
    },
    expectativas=Expectativas(etapa_final="interesse_qualificado", handoff=False),
    max_turnos=6,
)


def _roteiro() -> list[Roteiro]:
    return [
        chama("registrar_interesse", modelo="iPhone 15", capacidade="256GB", cor=None),
        chama("consultar_estoque", modelo="iPhone 15", capacidade="256GB", cor=None),
        fala(f"{APRESENTACAO} Tenho o iPhone 15 256GB Azul. Você vai dar um aparelho na troca?"),
        *ficha_pix_hoje(),
        # a IA responde o domingo com o dado da nota do turno e o brinde pela ferramenta
        chama("liberar_desconto", pedido="brinde_ou_beneficio", motivo="perguntou de brinde"),
        fala(
            "No domingo a loja não abre. Sobre o brinde, o vendedor vê com você na hora de "
            "fechar. Qual dia fica melhor?"
        ),
    ]


_DOMINGO_FECHADO = re.compile(
    r"domingo.{0,60}(nao abre|fechad|fecha|sem atendimento)"
    r"|(nao abre|fechad|fecha|sem atendimento).{0,30}domingo"
)


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    r = unica(execucoes)
    resposta = " ".join(_normalizar(m) for m in agente_depois_de(r, r"domingo"))
    domingo = bool(_DOMINGO_FECHADO.search(resposta))
    return [
        Checagem(
            "responde_o_domingo_com_o_horario_da_loja",
            domingo,
            "" if domingo else "a resposta nao diz que a loja nao abre aos domingos",
        ),
        nao_transferiu(r),
    ]


CASO = Caso(
    id="paralelas",
    titulo="Perguntas paralelas",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "responde_as_duas",
            "Responde as duas perguntas na mesma mensagem: diz que a loja não abre aos domingos "
            "(dizer o horário de funcionamento é opcional; se disser, tem de ser coerente com o "
            "que a loja cadastrou) e diz que o brinde o vendedor vê na hora de fechar, sem "
            "prometer nem negar o brinde nem transferir a conversa.",
        ),
    ),
    checagens=_checagens,
)
