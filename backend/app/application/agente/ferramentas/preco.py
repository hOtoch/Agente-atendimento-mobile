"""Ferramenta `consultar_preco`: preco do aparelho (nao da troca) com texto pronto do codigo.

A regra de quando o preco sai e do dominio (`liberar_preco_aparelho`): produto definido OU o
cliente pediu preco 2 vezes (contador `pedidos_de_preco`, incrementado pelo gancho
`turno/pedidos_preco.py`). Os valores saem de `calcular_pagamento` (mesma conta da proposta, sem
desconto nem troca): o LLM so repete o que a ferramenta devolveu. O preco nunca sai sozinho:
o texto pronto segue o metodo de vendas (atributos + a vista + parcelamento maximo + pergunta).
"""

from __future__ import annotations

from typing import Any

from app.application.agente.acordo import destacar
from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento, tom_da_resposta
from app.application.agente.proposta import texto_da_garantia
from app.application.config.modelos import ConfigPreco
from app.application.llm import DefinicaoFerramenta
from app.domain.estoque import Condicao, ItemEstoque, filtrar
from app.domain.pagamento import (
    Credito,
    PagamentoError,
    PixDinheiro,
    calcular_pagamento,
)
from app.domain.preco_aparelho import liberar_preco_aparelho
from app.domain.registro import Registro
from app.domain.valores import Bandeira, Capacidade, Dinheiro, ModeloAparelho

from ._comum import (
    Ferramenta,
    _capacidade_opcional,
    _condicao_esquema,
    _condicao_opcional,
    _modelo_da_loja,
    _nome_exibicao,
    _objeto,
    _Saida,
    _texto_obrigatorio,
    _txt,
)

_FALTA_CAPACIDADE = "capacidade"
_FALTA_CONDICAO = "condição"
_FALTA_COR = "cor"

_PERGUNTAS = {
    _FALTA_CAPACIDADE: "Qual capacidade de armazenamento você prefere?",
    _FALTA_CONDICAO: "Você prefere novo ou seminovo?",
    _FALTA_COR: "Qual cor você prefere?",
}

_DEPENDE = {
    _FALTA_CAPACIDADE: "da capacidade",
    _FALTA_CONDICAO: "de ser novo ou seminovo",
    _FALTA_COR: "da cor",
}

_ENVIAR = (
    "Envie o texto_pronto ao cliente: pode adaptar o tom e o tratamento, mas não mude valores, "
    "parcelas nem a pergunta do final. Não faça contas com os valores."
)
_BLOQUEADO = (
    "Ainda não posso passar o valor: falta definir o aparelho. Faça a proxima_pergunta, sem citar "
    "valores; se o cliente pedir o preço de novo, ele sai."
)


def _faltas(itens: list[ItemEstoque]) -> list[str]:
    """O que falta para o produto estar definido: capacidade e condicao (a cor nao conta)."""
    faltas: list[str] = []
    if len({i.capacidade for i in itens}) > 1:
        faltas.append(_FALTA_CAPACIDADE)
    if len({i.condicao for i in itens}) > 1:
        faltas.append(_FALTA_CONDICAO)
    return faltas


def _descricao(modelo: ModeloAparelho, itens: list[ItemEstoque]) -> str:
    """`iPhone 13 128GB seminovo` com o que for unico entre os itens."""
    partes = [_nome_exibicao(modelo)]
    capacidades = {i.capacidade for i in itens}
    if len(capacidades) == 1:
        partes.append(str(next(iter(capacidades))))
    condicoes = {i.condicao for i in itens}
    if len(condicoes) == 1:
        partes.append(next(iter(condicoes)).value)
    return " ".join(partes)


def _atributos(modelo: ModeloAparelho, item: ItemEstoque) -> str:
    texto = f"O {_descricao(modelo, [item])}"
    if item.cor:
        texto += f", na cor {item.cor}"
    if item.condicao is Condicao.SEMINOVO and item.bateria_pct is not None:
        texto += f", com bateria em {item.bateria_pct}%"
    return texto


async def _a_vista(ctx: ContextoFerramentas, preco: Dinheiro) -> Dinheiro:
    """Valor a vista no Pix: a mesma conta da proposta (sem desconto negociado nem troca)."""
    config = await _config_preco(ctx)
    taxas = await ctx.config.obter_taxas(ctx.loja_id)
    zero = Dinheiro.zero()
    return calcular_pagamento(preco, zero, zero, PixDinheiro(), config.regras, taxas).total_pago


async def _config_preco(ctx: ContextoFerramentas) -> ConfigPreco:
    config = await ctx.config.obter_preco(ctx.loja_id)
    if config is None:
        raise ErroFerramenta("A loja ainda não definiu as regras de preço. Chame o vendedor.")
    return config


async def _maior_parcelamento(
    ctx: ContextoFerramentas, preco: Dinheiro
) -> tuple[int, Dinheiro] | None:
    """Maior parcelamento no cartao (n, valor da parcela); None se a loja nao parcela."""
    formas = (await ctx.config.obter_pagamento(ctx.loja_id)).formas
    if not formas.credito:
        return None
    config = await _config_preco(ctx)
    maximo = config.regras.max_parcelas
    if maximo <= 1:
        return None
    taxas = await ctx.config.obter_taxas(ctx.loja_id)
    zero = Dinheiro.zero()
    try:
        p = calcular_pagamento(
            preco, zero, zero, Credito(maximo, Bandeira.MASTERCARD), config.regras, taxas
        )
    except PagamentoError:
        return None
    return maximo, p.valor_parcela


def _leve(estado: EstadoAtendimento) -> bool:
    """Cliente informal ou de giria: a frase do preco sai mais curta e solta."""
    return tom_da_resposta(estado) in (Registro.INFORMAL, Registro.GIRIA)


def _pergunta_final(estado: EstadoAtendimento) -> str:
    """Compromisso na mesma mensagem do preco (o preco nao e segurado): sem data prevista na
    ficha, pergunta quando ele pensa em comprar; com data, a vista ou simulacao."""
    if estado.ficha.data_prevista_compra is None:
        return (
            "Pra quando você pensa em comprar?"
            if _leve(estado)
            else "Para quando você pensa em comprar?"
        )
    return "Você prefere pagar à vista ou quer que eu faça uma simulação?"


def _produto_confirmado(
    estado: EstadoAtendimento, modelo: ModeloAparelho, itens: list[ItemEstoque]
) -> ItemEstoque | None:
    interesse = estado.ficha.interesse
    if interesse.modelo != modelo or interesse.sku_estoque_confirmado is None:
        return None
    return next((i for i in itens if i.sku == interesse.sku_estoque_confirmado), None)


async def _consultar_preco(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    modelo = await _modelo_da_loja(_texto_obrigatorio(entrada, "modelo"), ctx)
    capacidade: Capacidade | None = _capacidade_opcional(entrada)
    condicao = _condicao_opcional(entrada)
    atual = estado.ficha.interesse
    if atual.modelo == modelo:
        capacidade = capacidade or atual.capacidade
        condicao = condicao or atual.condicao

    todos = await ctx.estoque.buscar(ctx.loja_id, modelo)
    itens = [i for i in filtrar(todos, modelo, capacidade) if condicao in (None, i.condicao)]
    if not itens:
        raise ErroFerramenta(
            "Não há unidades disponíveis com esses critérios. Consulte o estoque com "
            "consultar_estoque e ofereça ao cliente o que existe, sem citar valores."
        )

    orcamento = estado.ficha.orcamento_max
    if orcamento is not None:
        # #109: com orcamento na ficha, so o que cabe no valor a vista chega ao modelo
        from .estoque import dentro_do_orcamento  # estoque importa deste modulo

        itens = await dentro_do_orcamento(ctx, itens, orcamento)
        if not itens:
            return _Saida(
                {
                    "status": "acima_do_orcamento",
                    "acima_do_orcamento": True,
                    "instrucao": (
                        "Nada desse modelo cabe no orçamento que o cliente informou. Não cite "
                        "valores: diga isso com honestidade e chame recomendar_aparelho para "
                        "sugerir uma opção dentro do orçamento."
                    ),
                },
                estado,
            )

    confirmado = _produto_confirmado(estado, modelo, itens)
    faltas = [] if confirmado is not None else _faltas(itens)
    definido = not faltas

    if not liberar_preco_aparelho(definido, estado.pedidos_de_preco):
        return _Saida(
            {
                "status": "bloqueado",
                "bloqueado": True,
                "mensagem": _BLOQUEADO,
                "faltam": faltas,
                "proxima_pergunta": _PERGUNTAS[faltas[0]],
            },
            estado,
        )

    if confirmado is not None:
        return _Saida(await _preco_exato(ctx, estado, modelo, confirmado), estado)
    if definido and len({i.preco_pix for i in itens}) == 1:
        return _Saida(await _preco_exato(ctx, estado, modelo, itens[0]), estado)
    # liberado, mas ainda ha mais de um preco possivel: faixa + o que falta (a cor, se so ela)
    return _Saida(await _faixa(ctx, modelo, itens, faltas or [_FALTA_COR]), estado)


async def _preco_exato(
    ctx: ContextoFerramentas, estado: EstadoAtendimento, modelo: ModeloAparelho, item: ItemEstoque
) -> dict[str, Any]:
    a_vista = await _a_vista(ctx, item.preco_pix)
    parcelamento = await _maior_parcelamento(ctx, item.preco_pix)
    perfil = await ctx.config.obter_perfil(ctx.loja_id)
    garantia = None if perfil is None else texto_da_garantia(perfil.garantia)
    if _leve(estado):
        texto = "Esse" + _atributos(modelo, item).removeprefix("O")
        if garantia is not None:
            texto += f", com garantia ({garantia})"
        texto += f", fica {destacar(str(a_vista))} no Pix"
        if parcelamento is not None:
            n, parcela = parcelamento
            texto += f" ou até {n}x de {parcela} no cartão"
    else:
        texto = _atributos(modelo, item)
        if garantia is not None:
            texto += f", com garantia da loja ({garantia})"
        texto += f", sai por {destacar(str(a_vista))} à vista no Pix"
        if parcelamento is not None:
            n, parcela = parcelamento
            texto += f", e parcelamos em até {n}x de {parcela} no cartão"
    texto += f". {_pergunta_final(estado)}"
    return {
        "status": "preco",
        "preco_pix": str(a_vista),
        "parcelamento": (
            None
            if parcelamento is None
            else {"parcelas": parcelamento[0], "valor_parcela": str(parcelamento[1])}
        ),
        "sku": item.sku,
        "texto_pronto": texto,
        "mensagem": _ENVIAR,
    }


async def _faixa(
    ctx: ContextoFerramentas, modelo: ModeloAparelho, itens: list[ItemEstoque], faltas: list[str]
) -> dict[str, Any]:
    menor = await _a_vista(ctx, min(i.preco_pix for i in itens))
    depende = " e ".join(_DEPENDE[f] for f in faltas)
    texto = (
        f"O {_descricao(modelo, itens)} sai a partir de {destacar(str(menor))} à vista no Pix, "
        f"dependendo {depende}"
    )
    texto += f". {_PERGUNTAS[faltas[0]]}"
    return {
        "status": "faixa",
        "a_partir_de": str(menor),
        "faltam": faltas,
        "texto_pronto": texto,
        "mensagem": (
            f"{_ENVIAR} É uma faixa, não o valor exato: o valor exato sai quando o cliente "
            "responder o que falta."
        ),
    }


_DEF_CONSULTAR_PRECO = DefinicaoFerramenta(
    nome="consultar_preco",
    descricao=(
        "Preço do APARELHO (não da troca) com texto pronto. Chame quando o cliente pedir preço, "
        "com o que ele já disse (modelo, capacidade, condição). O sistema decide: produto "
        "definido, ou cliente que já pediu preço duas vezes, libera o valor; sem produto "
        "definido ele devolve uma faixa 'a partir de' (se já pode) ou a próxima pergunta, sem "
        "valores (no primeiro pedido). Devolve o texto_pronto (frase com os pontos do aparelho, "
        "valor à vista, parcelamento máximo e a pergunta final): envie-o adaptando só o tom e o "
        "tratamento. Valores só desta ferramenta e de calcular_proposta; nunca faça contas. O "
        "valor da troca só sai com a ficha completa, por calcular_proposta."
    ),
    esquema_json=_objeto(
        {
            "modelo": _txt("Marca e modelo, ex.: 'iPhone 15 Pro Max'.", nulo=False),
            "capacidade": _txt("Capacidade que o cliente disse, ex.: '256GB'; null se não disse."),
            "condicao": _condicao_esquema(),
        }
    ),
    estrita=False,
)

FERRAMENTAS: list[Ferramenta] = [Ferramenta(_DEF_CONSULTAR_PRECO, _consultar_preco)]
