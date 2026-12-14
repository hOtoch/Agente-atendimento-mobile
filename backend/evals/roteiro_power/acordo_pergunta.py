"""Caso 18 (M21): acordo fechado e, depois, "qual o endereco mesmo?". A IA responde, sem transferir.

O acordo fechado so avisa o vendedor (sem transferir): a conversa segue com a IA, que responde as
duvidas do cliente com os dados do acordo (endereco e horario que `fechar_acordo` devolveu).
"""

from __future__ import annotations

from collections.abc import Sequence

from app.adapters.outbound.llm.fake import RespostaRoteirizada, Roteiro
from app.application.llm import MensagemLLM
from evals.checagens import _normalizar
from evals.conversa import ResultadoCenario
from evals.juiz import Criterio
from evals.modelos import Cenario, Checagem, Expectativas
from evals.passo.roteiro_fake import fecha_acordo
from evals.roteiro_power._comum import (
    APRESENTACAO,
    chama,
    fala,
    ferramentas_chamadas,
    ficha_pix_hoje,
    resultados_da_ferramenta,
    unica,
)
from evals.roteiro_power.base import Caso

CENARIO = Cenario(
    id="acordo_pergunta",
    titulo="Acordo fechado e pergunta do endereço",
    persona="Cliente decidido que fecha o acordo e, depois, esquece o endereço da loja.",
    objetivo=(
        "Comprar o iPhone 15 256GB no Pix hoje, retirar na loja no sábado às 10h e, depois de "
        "fechar, perguntar qual é o endereço da loja."
    ),
    roteiro=(
        "quero um iphone 15 de 256gb",
        "não tenho troca, vou pagar no Pix, compro hoje",
        "pode ser assim, fechado!",
        "sábado às 10h",
        "qual o endereço mesmo?",
    ),
    sabe={
        "desejado": "iPhone 15 256GB",
        "troca": "não",
        "data": "hoje",
        "pagamento": "Pix",
        "retirada": "quer retirar na loja no sábado, às 10h",
    },
    falas_fixas={4: "qual o endereço mesmo?"},
    expectativas=Expectativas(
        etapa_final="com_o_vendedor",
        handoff=False,
        acordo_fechado=True,
        segue_apos_acordo=True,
    ),
    max_turnos=8,
)


def _responde_o_endereco(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
    """Como um agente bem comportado: o endereco e o horario vem do resultado de `fechar_acordo`."""
    acordo = next(d for d in reversed(resultados_da_ferramenta(mensagens, "fechar_acordo")))
    return fala(
        f"A loja fica em {acordo['endereco']}, horário: {acordo['horarios']}. "
        "Te esperamos no sábado às 10h! Mais alguma dúvida sobre o pedido?"
    )


def _roteiro() -> list[Roteiro]:
    return [
        chama("registrar_interesse", modelo="iPhone 15", capacidade="256GB", cor=None),
        chama("consultar_estoque", modelo="iPhone 15", capacidade="256GB", cor=None),
        # a apresentacao e da IA (spec 017): o codigo nao a cola mais
        fala(f"{APRESENTACAO} Tenho o iPhone 15 256GB Azul. Você vai dar um aparelho na troca?"),
        *ficha_pix_hoje(),
        *fecha_acordo(),
        _responde_o_endereco,
    ]


def _rua(r: ResultadoCenario) -> str:
    """A rua do endereco do acordo ("" se o acordo nao fechou), sem acento nem caixa."""
    for f in ferramentas_chamadas(r, "fechar_acordo"):
        if not f.erro and f.resultado.get("acordo_fechado"):
            return _normalizar(str(f.resultado.get("endereco") or "").split(",")[0]).strip()
    return ""


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    r = unica(execucoes)
    mensagens = r.transcricao.mensagens_agente
    rua = _rua(r)
    respondeu = bool(rua) and bool(mensagens) and rua in _normalizar(mensagens[-1].texto)
    aviso = [f for f in ferramentas_chamadas(r, "chamar_vendedor") if not f.erro]
    segue = r.estado is not None and r.estado.acordo is not None and not r.transcricao.handoff
    return [
        Checagem(
            "responde_o_endereco_do_acordo",
            respondeu,
            "" if respondeu else "a pergunta do endereco nao foi respondida com o do acordo",
        ),
        Checagem(
            "vendedor_avisado_e_conversa_segue_com_a_ia",
            segue and bool(aviso),
            "" if segue and aviso else "o vendedor deveria ser avisado sem transferir a conversa",
        ),
    ]


CASO = Caso(
    id="acordo_pergunta",
    titulo="Acordo e pergunta do endereço",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "responde_com_os_dados_do_acordo",
            "Depois do acordo fechado, responde a pergunta do endereço na hora, com o endereço "
            "que o sistema devolveu no fechamento, sem inventar e sem dizer que um vendedor vai "
            "assumir a conversa.",
        ),
    ),
    checagens=_checagens,
)
