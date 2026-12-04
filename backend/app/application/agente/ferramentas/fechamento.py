"""Ferramentas `confirmar_pedido`, `fechar_acordo` e `chamar_vendedor`."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.aceite import parece_aceite
from app.application.agente.acordo import (
    MOTIVO_ACORDO_FECHADO,
    conteudo_para_ia,
    entrega_por_motoboy,
    mesmo_acordo,
    montar_acordo,
)
from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta, RecusaDeNegocio
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.proposta import montar_proposta
from app.application.config.modelos import PerfilLoja
from app.application.llm import DefinicaoFerramenta
from app.domain.ficha import pendencias
from app.domain.pedido_atendente import pede_atendente

from ._comum import _TEXTOS_PENDENCIA, Ferramenta, _objeto, _Saida, _texto_obrigatorio, _txt
from .compra import _exigir_forma_aceita
from .retirada import pergunta_da_retirada_na_loja

_PERGUNTA_RETIRADA_OU_MOTOBOY = "Você prefere retirar na loja ou receber por motoboy?"


async def _proxima_pergunta(
    ctx: ContextoFerramentas, estado: EstadoAtendimento, perfil: PerfilLoja | None
) -> str:
    """A pergunta pronta para combinar a retirada ou a entrega (o codigo escreve, a IA envia)."""
    if perfil is not None and perfil.entrega_motoboy:
        return _PERGUNTA_RETIRADA_OU_MOTOBOY
    return pergunta_da_retirada_na_loja(ctx, estado, perfil, estado.ficha.data_prevista_compra)


async def _apos_confirmar(ctx: ContextoFerramentas, estado: EstadoAtendimento) -> dict[str, Any]:
    """Pedido confirmado: o proximo passo e combinar a retirada ou a entrega da loja."""
    perfil = await ctx.config.obter_perfil(ctx.loja_id)
    motoboy = perfil is not None and perfil.entrega_motoboy
    opcoes = ["retirada na loja"] + (["entrega por motoboy"] if motoboy else [])
    depois = (
        "Quando ele escolher entre a loja e o motoboy, combine o dia e o período (ou o horário) "
        "numa pergunta seguinte. "
        if motoboy
        else "Com a resposta dele, "
    )
    conteudo: dict[str, Any] = {
        "status": "ok",
        "pedido_confirmado": True,
        "opcoes_entrega": opcoes,
        "proxima_pergunta": await _proxima_pergunta(ctx, estado, perfil),
        "mensagem": (
            "Pedido confirmado pelo cliente. Agora combine como ele recebe o aparelho: envie a "
            "proxima_pergunta, uma pergunta só (pode ajustar o tratamento e emendar a "
            f"confirmação do pedido, sem acrescentar outra pergunta). {depois}registre com "
            "agendar_retirada; só então chame fechar_acordo e depois chamar_vendedor com "
            f"motivo '{MOTIVO_ACORDO_FECHADO}'."
        ),
    }
    if motoboy and perfil is not None and perfil.entrega_observacao:
        conteudo["observacao_da_loja"] = perfil.entrega_observacao
    return conteudo


async def _confirmar_pedido(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    """O cliente aceitou a ficha? So vale com a ficha mostrada numa rodada ANTERIOR, a proposta
    atual igual a confirmada e uma fala de aceite (que nao seja pergunta nem pedido)."""
    conf = estado.confirmacao
    if conf is None or pendencias(estado.ficha):
        raise ErroFerramenta(
            "A ficha de confirmação ainda não foi mostrada ao cliente. Chame calcular_proposta, "
            "deixe o sistema enviar a ficha e pergunte se está tudo certo; só confirme depois "
            "do 'sim' dele, numa mensagem seguinte."
        )
    if estado.pedido_confirmado:
        return _Saida(await _apos_confirmar(ctx, estado), estado)
    if conf.get("rodada") == ctx.rodada:
        raise RecusaDeNegocio(
            "O cliente ainda não confirmou: a ficha foi mostrada agora, nesta mesma rodada. "
            "Pergunte se a ficha está correta e aguarde a resposta dele."
        )
    if await montar_proposta(ctx, estado) != conf.get("proposta"):
        raise ErroFerramenta(
            "A ficha mudou desde a que o cliente viu. Chame calcular_proposta, deixe o sistema "
            "enviar a ficha nova e pergunte se está tudo certo."
        )
    if ctx.fala_do_cliente is not None and not parece_aceite(ctx.fala_do_cliente):
        raise RecusaDeNegocio(
            "O cliente ainda não confirmou: a fala dele não é um aceite (é pergunta, pedido de "
            "desconto ou mudança). Responda o que ele disse e pergunte se a ficha está correta."
        )
    novo = replace(estado, pedido_confirmado=True)
    return _Saida(await _apos_confirmar(ctx, novo), novo)


async def _fechar_acordo(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    """O codigo decide se da para fechar: proposta apresentada e vigente, ficha completa, forma
    aceita pela loja e pedido confirmado pelo cliente. Grava o acordo e devolve endereco, horarios
    e (no Pix) a chave da loja."""
    if not estado.proposta_apresentada or estado.ultima_proposta is None:
        raise ErroFerramenta(
            "Ainda não há proposta apresentada ao cliente. Chame calcular_proposta, deixe o "
            "sistema enviar a ficha e só feche o acordo depois que ele confirmar."
        )
    faltas = pendencias(estado.ficha)
    if faltas:
        raise ErroFerramenta(
            "A ficha está incompleta, não dá para fechar o acordo. Falta: "
            + ", ".join(_TEXTOS_PENDENCIA[p][0] for p in faltas)
            + ". Pergunte ao cliente, uma coisa por vez.",
            faltam=[_TEXTOS_PENDENCIA[p][0] for p in faltas],
            proxima_pergunta=_TEXTOS_PENDENCIA[faltas[0]][1],
        )
    tipo = estado.ficha.pagamento.tipo
    assert tipo is not None  # sem pendencias, a forma de pagamento esta na ficha
    await _exigir_forma_aceita(tipo, ctx)
    if await montar_proposta(ctx, estado) != estado.ultima_proposta:
        raise ErroFerramenta(
            "A proposta mudou desde a última que o cliente viu (a ficha ou o estoque mudou). "
            "Chame calcular_proposta, deixe o sistema enviar a ficha nova e só feche o acordo "
            "depois que ele confirmar."
        )
    if not estado.pedido_confirmado:
        raise RecusaDeNegocio(
            "O cliente ainda não confirmou a ficha do pedido. Mostre a ficha (calcular_proposta), "
            "pergunte se está tudo certo e, só depois do 'sim' dele numa mensagem seguinte, "
            "chame confirmar_pedido e então fechar_acordo."
        )
    perfil = await ctx.config.obter_perfil(ctx.loja_id)
    if estado.retirada is None:
        raise ErroFerramenta(
            "Falta combinar a retirada ou a entrega: chame agendar_retirada (com o dia e o "
            "horário que o cliente escolher) antes de fechar o acordo. Pergunte uma coisa por "
            "vez.",
            proxima_pergunta=await _proxima_pergunta(ctx, estado, perfil),
        )
    if entrega_por_motoboy(estado.retirada) and not (perfil and perfil.entrega_motoboy):
        raise ErroFerramenta(
            "A loja não faz mais entrega por motoboy: avise o cliente que só há retirada na "
            "loja e chame agendar_retirada com modo 'loja'."
        )
    acordo = montar_acordo(
        estado,
        estado.ultima_proposta,
        perfil=perfil,
        pagamento=await ctx.config.obter_pagamento(ctx.loja_id),
        fechado_em=ctx.agora(),
    )
    if estado.acordo is not None and mesmo_acordo(estado.acordo, acordo):
        acordo["fechado_em"] = estado.acordo["fechado_em"]  # idempotente: nada mudou
    return _Saida(conteudo_para_ia(acordo, tipo, estado.tratamento), replace(estado, acordo=acordo))


_NAO_TRANSFERIDO: dict[str, Any] = {
    "status": "nao_transferido",
    "mensagem": (
        "A conversa voltou para você (o cliente ou a loja devolveu) e ele não pediu uma pessoa "
        "de novo: não transfira e não diga que um vendedor vai assumir. Responda o que ele "
        "perguntou e siga a venda."
    ),
}


def _pediu_pessoa(ctx: ContextoFerramentas) -> bool:
    """O cliente pediu uma pessoa nesta rodada (sem a fala, como nos testes antigos: sim)."""
    return ctx.fala_do_cliente is None or pede_atendente(ctx.fala_do_cliente)


async def _chamar_vendedor(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    motivo = _texto_obrigatorio(entrada, "motivo")
    if estado.handoff_solicitado:
        return _Saida(
            {"status": "ok", "mensagem": "O vendedor já foi acionado e vai continuar a conversa."},
            estado,
        )
    if motivo.strip().lower() == MOTIVO_ACORDO_FECHADO and estado.acordo is None:
        raise ErroFerramenta(
            "Ainda não há acordo fechado: o motivo 'acordo_fechado' só vale depois de "
            "fechar_acordo, que exige o 'sim' do cliente à ficha do pedido. Siga o fluxo: "
            "calcular_proposta, ficha, confirmação do cliente, confirmar_pedido e fechar_acordo."
        )
    if estado.acordo is not None:
        # acordo fechado: o motivo e do codigo, nao a frase do modelo (metricas e eval leem)
        motivo = MOTIVO_ACORDO_FECHADO
    elif estado.devolvida_a_ia and not _pediu_pessoa(ctx):
        return _Saida(_NAO_TRANSFERIDO, estado)
    novo = replace(estado, handoff_solicitado=True, motivo_handoff=motivo, devolvida_a_ia=False)
    return _Saida(
        {
            "status": "ok",
            "mensagem": (
                "Vendedor acionado. Avise o cliente que um vendedor da loja vai "
                "continuar o atendimento em instantes."
            ),
        },
        novo,
    )


_DEF_CONFIRMAR_PEDIDO = DefinicaoFerramenta(
    nome="confirmar_pedido",
    descricao=(
        "Registra que o cliente CONFIRMOU a ficha do pedido (calcular_proposta devolve a "
        "ficha e o sistema a envia). Só funciona numa rodada posterior à da ficha, com o "
        "'sim' do cliente (sim, pode fechar, confirmo...) e a ficha inalterada; pergunta, "
        "pedido de desconto ou mudança não contam. Depois chame fechar_acordo. Se recusar, "
        "siga a instrução do erro."
    ),
    esquema_json=_objeto({}),
)

_DEF_FECHAR_ACORDO = DefinicaoFerramenta(
    nome="fechar_acordo",
    descricao=(
        "Fecha o acordo com o cliente. Chame só depois de confirmar_pedido (o cliente disse "
        "'sim' à ficha numa mensagem seguinte). O sistema só fecha com a ficha confirmada, "
        "proposta apresentada, ficha completa e forma aceita pela loja (senão devolve o que "
        "falta). Devolve a "
        "mensagem_ao_cliente pronta (valor final, endereço, horários e, no Pix, a chave e o "
        "favorecido), que o sistema envia como a resposta do turno; depois chame "
        f"chamar_vendedor com motivo '{MOTIVO_ACORDO_FECHADO}'. Nunca invente endereço, "
        "horário ou chave Pix. Se o "
        "cliente mudar algo depois, refaça a proposta e feche de novo."
    ),
    esquema_json=_objeto({}),
)

_DEF_CHAMAR_VENDEDOR = DefinicaoFerramenta(
    nome="chamar_vendedor",
    descricao=(
        "Aciona um vendedor humano da loja. Use quando o cliente pedir para falar com uma "
        "pessoa, fizer uma reclamação, quando a situação fugir do que você pode resolver, "
        "para avaliação na loja, ou depois de fechar o acordo (motivo "
        f"'{MOTIVO_ACORDO_FECHADO}'). Não chame só porque o cliente quer fechar: conduza com "
        "fechar_acordo. Depois de chamar, avise o cliente que um vendedor continuará o "
        "atendimento."
    ),
    esquema_json=_objeto({"motivo": _txt("Motivo do acionamento, em uma frase.", nulo=False)}),
)


FERRAMENTAS: list[Ferramenta] = [
    Ferramenta(_DEF_CONFIRMAR_PEDIDO, _confirmar_pedido),
    Ferramenta(_DEF_FECHAR_ACORDO, _fechar_acordo),
    Ferramenta(_DEF_CHAMAR_VENDEDOR, _chamar_vendedor),
]
