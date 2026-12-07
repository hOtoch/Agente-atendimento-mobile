"""Ferramenta `enviar_foto`: a foto do aparelho escolhido, antes de falar de preco.

O codigo decide: so depois do item escolhido, uma vez por item na conversa, e a foto sai pelo
canal ANTES do texto da rodada (o texto so e enviado quando o LLM termina as ferramentas). A
imagem so e enviada, nunca analisada: nenhuma chamada ao LLM com ela. Ferramenta nao estrita:
a validacao fica no handler (limite de unioes do modo estrito da API).
"""

from __future__ import annotations

import logging
from dataclasses import replace

from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento
from app.application.llm import DefinicaoFerramenta
from app.domain.catalogo import chave_cor
from app.domain.estoque import ItemEstoque
from app.domain.foto import chave_sku, escolher_foto
from app.domain.intencoes import TipoPergunta, extrair_perguntas

from ._comum import Ferramenta, _objeto, _Saida, _texto_obrigatorio, _txt

log = logging.getLogger(__name__)

_PROXIMO_PASSO_ENVIADA = (
    "A foto já foi enviada ao cliente (ela sai antes do seu texto). Aprove a escolha dele com "
    "um elogio curto e verdadeiro e siga para o próximo passo; não descreva a imagem."
)
_PROXIMO_PASSO_SEM_FOTO = (
    "Não há foto para mostrar; não comente foto. Aprove a escolha do cliente com um elogio "
    "curto e verdadeiro, ligado a um atributo real do aparelho (cor, câmera, memória, bateria) "
    "e siga para o próximo passo. Não invente atributo."
)
_PROXIMO_PASSO_JA_ENVIADA = "Esse aparelho já foi mostrado ao cliente; siga a conversa."
_PROXIMO_PASSO_PEDIDA_SEM_FOTO = (
    "Não há foto dessa cor: diga ao cliente, com naturalidade, que não tem foto dessa cor "
    "(não mande foto de outra cor nem do modelo) e volte à pergunta pendente do atendimento."
)
_PROXIMO_PASSO_PEDIDA_ENVIADA = (
    "A foto já foi enviada ao cliente (ela sai antes do seu texto). Diga em uma frase curta que "
    "mandou a foto e volte à pergunta pendente do atendimento; não descreva a imagem."
)


def _item_escolhido(item: ItemEstoque, estado: EstadoAtendimento) -> bool:
    """O cliente ja escolheu este item: confirmado, ou modelo + capacidade + cor batendo."""
    interesse = estado.ficha.interesse
    if chave_sku(interesse.sku_estoque_confirmado) == chave_sku(item.sku):
        return True
    if interesse.modelo is None or interesse.capacidade is None or not interesse.cor:
        return False
    return (
        interesse.modelo == item.modelo
        and interesse.capacidade == item.capacidade
        and bool(item.cor)
        and chave_cor(interesse.cor, item.modelo) == chave_cor(item.cor, item.modelo)
    )


def _cliente_pediu_foto(ctx: ContextoFerramentas) -> bool:
    """A mensagem do cliente NESTA rodada e um pedido de foto ("tem foto do desert?")."""
    fala = ctx.fala_do_cliente
    if not fala:
        return False
    return any(p.tipo is TipoPergunta.FOTO for p in extrair_perguntas(fala))


def _oferecido_na_conversa(item: ItemEstoque, estado: EstadoAtendimento) -> bool:
    """O item e do aparelho que a conversa ja trouxe do estoque (`consultar_estoque` rodou e, se o
    cliente ja tem modelo de interesse, o item e desse modelo). Nao exige capacidade nem cor: e
    justamente o cliente vendo as cores que pede a foto de uma delas."""
    if not estado.estoque_consultado:
        return False
    modelo = estado.ficha.interesse.modelo
    return modelo is not None and modelo == item.modelo


async def _enviar_foto(
    entrada: dict[str, object], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    sku = _texto_obrigatorio(entrada, "sku")
    item = await ctx.estoque.obter(ctx.loja_id, sku)
    if item is None:
        raise ErroFerramenta(
            f"O sku '{sku}' não existe no estoque. Use apenas um sku devolvido por "
            "consultar_estoque."
        )
    escolhido = _item_escolhido(item, estado)
    pedida = not escolhido and _cliente_pediu_foto(ctx) and _oferecido_na_conversa(item, estado)
    if not escolhido and not pedida:
        raise ErroFerramenta(
            "Só envie a foto depois que o cliente escolher o aparelho: confirme o item com "
            "confirmar_item (ou tenha a capacidade e a cor escolhidas) e use o sku dele."
        )
    if any(chave_sku(enviado) == chave_sku(item.sku) for enviado in estado.fotos_enviadas):
        return _Saida(
            {"enviada": False, "ja_enviada": True, "proximo_passo": _PROXIMO_PASSO_JA_ENVIADA},
            estado,
        )

    sem_foto = _Saida(
        {
            "enviada": False,
            "proximo_passo": _PROXIMO_PASSO_PEDIDA_SEM_FOTO if pedida else _PROXIMO_PASSO_SEM_FOTO,
        },
        estado,
    )
    if ctx.fotos is None or ctx.enviar_imagem is None:
        return sem_foto
    # pedida antes da escolha: so a foto do SKU ou da cor pedida (a do modelo seria de outra cor)
    foto = escolher_foto(item, await ctx.fotos.listar(ctx.loja_id), exigir_cor=pedida)
    if foto is None:
        return sem_foto
    try:
        await ctx.enviar_imagem(foto.midia_url)
    except Exception:
        log.exception("falha ao enviar a foto do sku %s; a conversa segue sem ela", item.sku)
        return sem_foto
    novo = replace(estado, fotos_enviadas=(*estado.fotos_enviadas, item.sku))
    passo = _PROXIMO_PASSO_PEDIDA_ENVIADA if pedida else _PROXIMO_PASSO_ENVIADA
    return _Saida({"enviada": True, "proximo_passo": passo}, novo)


_DEF_ENVIAR_FOTO = DefinicaoFerramenta(
    nome="enviar_foto",
    descricao=(
        "Envia ao cliente a foto do aparelho (a imagem sai antes do seu texto). Use depois de "
        "confirmar o item com confirmar_item (ou com a capacidade e a cor escolhidas) e ANTES de "
        "falar de preço, passando o sku do item. Também vale quando o cliente PEDE a foto de uma "
        'cor que você já mostrou ("tem foto do desert?"): passe o sku dessa cor, como veio de '
        "consultar_estoque. Uma vez por aparelho. Siga o proximo_passo do resultado: sem foto da "
        "cor, diga que não tem, sem mandar foto de outra cor."
    ),
    esquema_json=_objeto(
        {"sku": _txt("sku do item escolhido, como veio de consultar_estoque.", nulo=False)}
    ),
    estrita=False,
)


FERRAMENTAS: list[Ferramenta] = [
    Ferramenta(_DEF_ENVIAR_FOTO, _enviar_foto),
]
