"""Valida o texto final contra o que o codigo sabe (#102): ultimo processador de saida.

Barra campo vazio virado texto, erro interno, a chave Pix fora do fechamento e, com o perfil
"emojis: nenhum", todo emoji (`texto_resposta.validar_saida`). A frase ruim e apagada (a frase
fixa so entra se o texto ficar vazio); o codigo nao cola lista de opcoes (spec 017). Cada correcao
grava o evento `saida_corrigida` com o tipo.
O texto devolvido e o que vai ao canal e a transcricao.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.texto_resposta import ContextoSaida, validar_saida
from app.application.agente.turno.tipos import ContextoTurno, SaidaProcessada
from app.domain.perfil_atendimento import UsoEmoji

EVENTO = "saida_corrigida"


def _txt(valor: Any) -> str | None:
    return valor.strip() if isinstance(valor, str) and valor.strip() else None


def _chave_de(pix: Any) -> str | None:
    return _txt(pix.get("chave")) if isinstance(pix, dict) else None


def _contexto(
    estado: EstadoAtendimento, resultados: Sequence[dict[str, Any]], *, sem_emoji: bool = False
) -> ContextoSaida:
    """O que a rodada devolveu: as chaves Pix e o fechamento.

    So o `fechar_acordo` (sem erro) traz a chave Pix e a mensagem pronta de fechamento.
    """
    chaves: list[str] = []
    fechamento: str | None = None
    for r in resultados:
        saida = r.get("saida")
        if r.get("nome") != "fechar_acordo" or r.get("erro") or not isinstance(saida, dict):
            continue
        if chave := _chave_de(saida.get("pix")):
            chaves.append(chave)
        fechamento = _txt(saida.get("mensagem_ao_cliente")) or fechamento
    acordo = estado.acordo
    informado = acordo.get("informado") if isinstance(acordo, dict) else None
    if isinstance(informado, dict) and (chave := _chave_de(informado.get("chave_pix"))):
        chaves.append(chave)
    return ContextoSaida(
        chaves_pix=tuple(dict.fromkeys(chaves)),
        fechamento=fechamento,
        sem_emoji=sem_emoji,
    )


async def processar(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    # "emojis: nenhum" do perfil de atendimento e um "nunca": o codigo tira, nao o prompt
    sem_emoji = ctx.voz is not None and ctx.voz.respostas.emoji is UsoEmoji.NENHUM
    validada = validar_saida(texto, _contexto(estado, resultados, sem_emoji=sem_emoji))
    return SaidaProcessada(
        texto=validada.texto,
        eventos=tuple((EVENTO, {"tipo": tipo}) for tipo in validada.correcoes),
    )
