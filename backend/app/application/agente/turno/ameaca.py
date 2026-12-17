"""Gancho `ameaca` (spec 024): "se nao der desconto eu vou embora" vira contraproposta ou vendedor.

Caso da rodada 4 (2026-12-09, PRD 024): o cliente escreveu "se nao der desconto eu vou embora" com
o preco do iPhone ja mostrado e a IA respondeu com outra pergunta de cadastro. A regra e do codigo
(CLAUDE.md 1.1), em tres camadas, sempre com `preco_mostrado` (spec 023) e o vendedor ainda nao
chamado (`domain/negociacao_fala.ameaca_ir_embora` le a fala):

1. `antes`: nota ao LLM para chamar `liberar_desconto` e responder com a contraproposta, e o
   candidato `NENHUM` (motivo `AMEACA`, spec 052): o decisor proibe pergunta nesse turno;
2. `falta` (verificador, spec 017): se a rodada terminou sem `liberar_desconto`,
   `comparar_concorrente` ou `chamar_vendedor`, a IA reescreve chamando a ferramenta;
3. `processar` (ultimo recurso, antes da `cor_mais_barata`): o proprio codigo roda o mesmo caminho
   de `liberar_desconto` e troca o texto pela oferta da cor mais barata, pelo degrau
   ("Consigo R$ X de desconto: sai por R$ Y a vista.") ou, sem degrau, pelo aviso de passagem ao
   vendedor (motivo negociacao). Com a ficha de confirmacao no ar o codigo nao age: a ficha refeita
   e da ferramenta.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas.negociacao import contraproposta
from app.application.agente.texto_resposta import e_mensagem_pronta
from app.application.agente.turno.invariante import aviso_de_handoff
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada, SaidaProcessada
from app.application.estoque import EstoqueIndisponivel
from app.domain.metricas import MOTIVO_NEGOCIACAO
from app.domain.negociacao_fala import ameaca_ir_embora
from app.domain.proximo_passo import Candidato, MotivoSemPergunta, Passo

EVENTO = "contraproposta_acrescentada"
_FERRAMENTAS_QUE_RESOLVEM = frozenset(
    {"liberar_desconto", "comparar_concorrente", "chamar_vendedor"}
)

_NOTA = (
    "O cliente ameaçou ir embora se não baixar o preço e o preço do aparelho já foi mostrado: "
    "chame `liberar_desconto` (pedido `mais_desconto`, ou `comparar_concorrente` se ele citou um "
    "valor) agora e responda com a contraproposta que ela devolver (ou, se passar ao vendedor, "
    "avise o cliente)."
)


def _ameaca_com_preco(ctx: ContextoTurno, estado: EstadoAtendimento) -> bool:
    return (
        estado.preco_mostrado is not None
        and not estado.handoff_solicitado
        and any(ameaca_ir_embora(t) for t in ctx.textos)
    )


def _resolvida(resultados: Sequence[dict[str, Any]]) -> bool:
    return any(r.get("nome") in _FERRAMENTAS_QUE_RESOLVEM and not r.get("erro") for r in resultados)


async def antes(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    if not _ameaca_com_preco(ctx, estado):
        return ResultadoEntrada(estado=estado)
    candidato = Candidato(Passo.NENHUM, origem="ameaca", motivo=MotivoSemPergunta.AMEACA)
    return ResultadoEntrada(estado=estado, notas=(_NOTA,), candidatos=(candidato,))


async def falta(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> str | None:
    """Verificador: a IA respondeu a ameaca sem chamar a ferramenta (nem passar ao vendedor)."""
    if (
        not texto.strip()
        or not _ameaca_com_preco(ctx, estado)
        or _resolvida(resultados)
        or e_mensagem_pronta(texto, resultados)
    ):
        return None
    return (
        "o cliente ameaçou ir embora se não baixar o preço. Chame `liberar_desconto` (pedido "
        "`mais_desconto`) e responda com a contraproposta que ela devolver"
    )


async def processar(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    if (
        not texto.strip()
        or not _ameaca_com_preco(ctx, estado)
        or estado.confirmacao is not None
        or _resolvida(resultados)
        or e_mensagem_pronta(texto, resultados)
        or ctx.estoque is None
        or ctx.config is None
    ):
        return SaidaProcessada(texto=texto)
    ferramentas = ContextoFerramentas(
        loja_id=ctx.loja_id,
        lead_id=ctx.lead_id,
        estoque=ctx.estoque,
        config=ctx.config,
        hoje=ctx.hoje,
        fala_do_cliente="\n".join(ctx.textos),
    )
    try:
        saida = await contraproposta(ferramentas, estado)
    except (ErroFerramenta, EstoqueIndisponivel):
        return SaidaProcessada(texto=texto)
    conteudo = saida.conteudo
    if conteudo.get("passou_ao_vendedor") is True:
        return SaidaProcessada(
            texto=aviso_de_handoff(MOTIVO_NEGOCIACAO),
            eventos=((EVENTO, {"tipo": "vendedor"}), ("handoff", {"motivo": MOTIVO_NEGOCIACAO})),
            estado=saida.estado,
        )
    pronto = conteudo.get("texto_pronto")
    if not isinstance(pronto, str) or not pronto.strip():
        return SaidaProcessada(texto=texto)
    tipo = "cor_mais_barata" if conteudo.get("cor_mais_barata_oferecida") else "degrau"
    return SaidaProcessada(
        texto=pronto.strip(), eventos=((EVENTO, {"tipo": tipo}),), estado=saida.estado
    )
