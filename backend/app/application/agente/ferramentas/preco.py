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
    PagamentoError,
    ParcelaAte,
    ParcelasInvalidas,
    PixDinheiro,
    calcular_pagamento,
    parcela_ate,
)
from app.domain.preco_aparelho import liberar_preco_aparelho
from app.domain.registro import Registro
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

from ._comum import (
    Ferramenta,
    _capacidade_opcional,
    _condicao_esquema,
    _condicao_opcional,
    _int_opcional,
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
    ctx: ContextoFerramentas, preco: Dinheiro, parcelas: int | None = None
) -> ParcelaAte | None:
    """Parcelamento no cartao pela MAIOR taxa entre as bandeiras (a bandeira nunca e perguntada):
    o numero pedido (limitado ao maximo da loja) ou o maximo; None se a loja nao parcela."""
    formas = (await ctx.config.obter_pagamento(ctx.loja_id)).formas
    if not formas.credito:
        return None
    config = await _config_preco(ctx)
    taxas = await ctx.config.obter_taxas(ctx.loja_id)
    try:
        return parcela_ate(preco, config.regras, taxas, parcelas)
    except ParcelasInvalidas:
        raise ErroFerramenta("O número de parcelas deve ser pelo menos 1.") from None
    except PagamentoError:
        return None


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
    parcelas = _int_opcional(entrada, "parcelas")
    if parcelas is not None and parcelas < 1:
        raise ErroFerramenta("O número de parcelas deve ser pelo menos 1.")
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

    # cliente que ignorou a pergunta da capacidade: a faixa "a partir de" sai ja no 1o pedido
    if not liberar_preco_aparelho(definido or estado.capacidade_ignorada, estado.pedidos_de_preco):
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
        return _Saida(await _preco_exato(ctx, estado, modelo, confirmado, parcelas), estado)
    if definido and len({i.preco_pix for i in itens}) == 1:
        return _Saida(await _preco_exato(ctx, estado, modelo, itens[0], parcelas), estado)
    # liberado, mas ainda ha mais de um preco possivel: faixa + o que falta (a cor, se so ela)
    return _Saida(await _faixa(ctx, estado, modelo, itens, faltas or [_FALTA_COR]), estado)


def _frase_parcelas(parcelamento: ParcelaAte, pedidas: int | None, leve: bool) -> str:
    """Parcelas no cartao pela maior taxa: sem numero pedido, "ate Nx de R$ X"; com numero,
    "Nx de ate R$ X"; acima do maximo da loja, diz que parcela ate o maximo."""
    n, parcela = parcelamento.parcelas, parcelamento.valor_parcela
    if pedidas is None:
        return f"até {n}x de {parcela} no cartão"
    if parcelamento.limitada_ao_maximo:
        if leve:
            return f"até {n}x de {parcela} no cartão (em {pedidas}x não dá)"
        return f"até {n}x de {parcela} no cartão (em {pedidas}x não é possível)"
    return f"{n}x de até {parcela} no cartão"


async def _preco_exato(
    ctx: ContextoFerramentas,
    estado: EstadoAtendimento,
    modelo: ModeloAparelho,
    item: ItemEstoque,
    parcelas: int | None = None,
) -> dict[str, Any]:
    a_vista = await _a_vista(ctx, item.preco_pix)
    parcelamento = await _maior_parcelamento(ctx, item.preco_pix, parcelas)
    perfil = await ctx.config.obter_perfil(ctx.loja_id)
    garantia = None if perfil is None else texto_da_garantia(perfil.garantia)
    if _leve(estado):
        texto = "Esse" + _atributos(modelo, item).removeprefix("O")
        if garantia is not None:
            texto += f", com garantia ({garantia})"
        texto += f", fica {destacar(str(a_vista))} no Pix"
        if parcelamento is not None:
            texto += " ou " + _frase_parcelas(parcelamento, parcelas, leve=True)
    else:
        texto = _atributos(modelo, item)
        if garantia is not None:
            texto += f", com garantia da loja ({garantia})"
        texto += f", sai por {destacar(str(a_vista))} à vista no Pix"
        if parcelamento is not None:
            texto += ", e parcelamos em " + _frase_parcelas(parcelamento, parcelas, leve=False)
    texto += f". {_pergunta_final(estado)}"
    return {
        "status": "preco",
        "preco_pix": str(a_vista),
        "parcelamento": (
            None
            if parcelamento is None
            else {
                "parcelas": parcelamento.parcelas,
                "valor_parcela": str(parcelamento.valor_parcela),
                "limitada_ao_maximo": parcelamento.limitada_ao_maximo,
            }
        ),
        "sku": item.sku,
        "texto_pronto": texto,
        "mensagem": _ENVIAR,
    }


def _pergunta_da_faixa(estado: EstadoAtendimento, faltas: list[str]) -> str:
    """Pergunta que fecha a faixa: a capacidade ou a condicao que falta (a capacidade que o
    cliente ignorou nao se repete); a cor nunca (so entra no fechamento). Sem o que perguntar,
    a pergunta de compromisso, como no preco exato."""
    for falta in faltas:
        if falta == _FALTA_COR or (falta == _FALTA_CAPACIDADE and estado.capacidade_ignorada):
            continue
        return _PERGUNTAS[falta]
    return _pergunta_final(estado)


async def _faixa(
    ctx: ContextoFerramentas,
    estado: EstadoAtendimento,
    modelo: ModeloAparelho,
    itens: list[ItemEstoque],
    faltas: list[str],
) -> dict[str, Any]:
    menor = await _a_vista(ctx, min(i.preco_pix for i in itens))
    depende = " e ".join(_DEPENDE[f] for f in faltas)
    texto = (
        f"O {_descricao(modelo, itens)} sai a partir de {destacar(str(menor))} à vista no Pix, "
        f"dependendo {depende}"
    )
    texto += f". {_pergunta_da_faixa(estado, faltas)}"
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
        "tratamento. Se o cliente pediu um número de parcelas, passe em `parcelas`: o valor sai "
        'pela maior taxa ("Nx de até R$ X"), sem perguntar a bandeira. Valores só desta '
        "ferramenta e de calcular_proposta; nunca faça contas. O "
        "valor da troca só sai com a ficha completa, por calcular_proposta."
    ),
    esquema_json=_objeto(
        {
            "modelo": _txt("Marca e modelo, ex.: 'iPhone 15 Pro Max'.", nulo=False),
            "capacidade": _txt("Capacidade que o cliente disse, ex.: '256GB'; null se não disse."),
            "condicao": _condicao_esquema(),
            "parcelas": {
                "type": ["integer", "null"],
                "description": (
                    "Número de parcelas que o cliente pediu no cartão (ex.: 10); null se ele "
                    "não pediu um número. Sem número, sai o parcelamento máximo da loja."
                ),
            },
        }
    ),
    estrita=False,
)

FERRAMENTAS: list[Ferramenta] = [Ferramenta(_DEF_CONSULTAR_PRECO, _consultar_preco)]
