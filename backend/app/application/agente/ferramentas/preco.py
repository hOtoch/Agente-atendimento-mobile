"""Ferramenta `consultar_preco`: preco do aparelho (nao da troca) com texto pronto do codigo.

A regra de quando o preco sai e do dominio (`liberar_preco_aparelho`): produto definido OU o
cliente pediu preco 2 vezes (contador `pedidos_de_preco`, incrementado pelo gancho
`turno/pedidos_preco.py`). Os valores saem de `calcular_pagamento` (mesma conta da proposta, sem
desconto nem troca): o LLM so repete o que a ferramenta devolveu. O preco nunca sai sozinho:
o texto pronto segue o metodo de vendas (atributos + a vista + parcelamento maximo + pergunta).

Perguntas laterais de pagamento (#253): a saida traz `cartao` (parcela e total, `sem_juros`),
`debito` (valor pela regra da loja) e, com `forma="misto"`, `misto` (entrada no Pix sem desconto e
o resto parcelado) ou `misto_recusado`. Tudo vem de `calcular_pagamento`/`parcela_ate`/
`entrada_do_misto`: o LLM so repete o que a ferramenta devolveu.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from app.application.agente.acordo import destacar
from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento, tom_da_resposta
from app.application.agente.proposta import texto_da_garantia
from app.application.config.modelos import ConfigPreco
from app.application.llm import DefinicaoFerramenta
from app.domain.estoque import Condicao, ItemEstoque, filtrar
from app.domain.pagamento import (
    Debito,
    EntradaDoMistoInvalida,
    EntradaMaisCredito,
    PagamentoError,
    ParcelaAte,
    ParcelasInvalidas,
    PixDinheiro,
    calcular_pagamento,
    entrada_do_misto,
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
    _texto_opcional,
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


_FORMA_DEBITO = "debito"
_FORMA_MISTO = "misto"
_MISTO_RECUSADO = "a loja não divide o pagamento"
_DEBITO_RECUSADO = "a loja não aceita débito"


@dataclass(frozen=True, slots=True)
class _Pedido:
    """O que o cliente pediu alem do preco: o debito ou o pagamento dividido (misto)."""

    forma: str | None = None
    entrada_pct: int | None = None
    entrada: Dinheiro | None = None


def _dinheiro_opcional(entrada: dict[str, Any], campo: str) -> Dinheiro | None:
    bruto = entrada.get(campo)
    if bruto is None:
        return None
    if isinstance(bruto, bool) or not isinstance(bruto, str | int | float):
        raise ErroFerramenta(f"O campo '{campo}' deve ser um valor em reais.")
    try:
        valor = Dinheiro.de(Decimal(str(bruto)) if isinstance(bruto, float) else bruto)
    except (ValueError, InvalidOperation):
        raise ErroFerramenta(f"Valor inválido em '{campo}': {bruto!r}.") from None
    if valor.negativo:
        raise ErroFerramenta(f"O campo '{campo}' não pode ser negativo.")
    return valor


def _pedido(entrada: dict[str, Any]) -> _Pedido:
    forma = _texto_opcional(entrada, "forma")
    if forma is None:
        return _Pedido()
    forma = forma.lower()
    if forma not in (_FORMA_DEBITO, _FORMA_MISTO):
        raise ErroFerramenta("A forma deve ser 'debito' ou 'misto' (ou fique em branco).")
    if forma == _FORMA_DEBITO:
        return _Pedido(forma)
    pct = _int_opcional(entrada, "entrada_pct")
    valor = _dinheiro_opcional(entrada, "entrada")
    if (pct is None) == (valor is None):
        raise ErroFerramenta(
            "No pagamento dividido, informe a entrada em `entrada_pct` (ex.: metade = 50) "
            "ou em `entrada` (valor em reais), um dos dois."
        )
    return _Pedido(forma, pct, valor)


async def _consultar_preco(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    pedido = _pedido(entrada)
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
        return _Saida(await _preco_exato(ctx, estado, modelo, confirmado, parcelas, pedido), estado)
    if definido and len({i.preco_pix for i in itens}) == 1:
        return _Saida(await _preco_exato(ctx, estado, modelo, itens[0], parcelas, pedido), estado)
    # liberado, mas ainda ha mais de um preco possivel: faixa + o que falta (a cor, se so ela)
    return _Saida(await _faixa(ctx, estado, modelo, itens, faltas or [_FALTA_COR]), estado)


def _frase_parcelas(
    parcelamento: ParcelaAte, pedidas: int | None, leve: bool, sem_juros: bool = False
) -> str:
    """Parcelas no cartao pela maior taxa: sem numero pedido, "ate Nx de R$ X"; com numero,
    "Nx de ate R$ X"; acima do maximo da loja, diz que parcela ate o maximo. Loja que nao repassa
    a taxa acrescenta "sem juros"."""
    n, parcela = parcelamento.parcelas, parcelamento.valor_parcela
    cartao = "no cartão sem juros" if sem_juros else "no cartão"
    if pedidas is None:
        return f"até {n}x de {parcela} {cartao}"
    if parcelamento.limitada_ao_maximo:
        if leve:
            return f"até {n}x de {parcela} {cartao} (em {pedidas}x não dá)"
        return f"até {n}x de {parcela} {cartao} (em {pedidas}x não é possível)"
    return f"{n}x de até {parcela} {cartao}"


async def _debito(ctx: ContextoFerramentas, preco: Dinheiro) -> Dinheiro | None:
    """Valor no debito pela regra da loja (normal, com taxa ou com desconto); None se nao ha."""
    formas = (await ctx.config.obter_pagamento(ctx.loja_id)).formas
    if not formas.debito:
        return None
    config = await _config_preco(ctx)
    taxas = await ctx.config.obter_taxas(ctx.loja_id)
    zero = Dinheiro.zero()
    try:
        return calcular_pagamento(preco, zero, zero, Debito(), config.regras, taxas).total_pago
    except PagamentoError:
        return None


@dataclass(frozen=True, slots=True)
class _Misto:
    entrada_pix: Dinheiro
    parcelas: int
    valor_parcela: Dinheiro


async def _misto(
    ctx: ContextoFerramentas, preco: Dinheiro, pedido: _Pedido, parcelas: int | None
) -> _Misto | None | Dinheiro:
    """Entrada no Pix (sem desconto) e o resto no cartao pela maior taxa. None = a loja nao divide;
    um `Dinheiro` = a entrada cobre o preco todo (vira Pix total)."""
    formas = (await ctx.config.obter_pagamento(ctx.loja_id)).formas
    if not formas.entrada_mais_credito:
        return None
    config = await _config_preco(ctx)
    try:
        entrada = entrada_do_misto(preco, pct=pedido.entrada_pct, valor=pedido.entrada)
    except EntradaDoMistoInvalida as erro:
        raise ErroFerramenta(f"Entrada inválida: {erro}") from None
    if entrada >= preco:
        return entrada
    n = (
        config.regras.max_parcelas
        if parcelas is None
        else min(parcelas, config.regras.max_parcelas)
    )
    taxas = await ctx.config.obter_taxas(ctx.loja_id)
    zero = Dinheiro.zero()
    try:
        proposta = calcular_pagamento(
            preco, zero, zero, EntradaMaisCredito(entrada, n), config.regras, taxas
        )
    except PagamentoError:
        return None
    return _Misto(entrada, n, proposta.valor_parcela)


def _texto_da_forma(
    pedido: _Pedido, debito: Dinheiro | None, misto: _Misto | None, sem_juros: bool
) -> str | None:
    """A frase do que o cliente pediu (debito ou misto); None se a loja nao oferece."""
    if pedido.forma == _FORMA_DEBITO and debito is not None:
        return f"no débito sai por {destacar(str(debito))}"
    if pedido.forma == _FORMA_MISTO and misto is not None:
        cartao = "no cartão sem juros" if sem_juros else "no cartão"
        return (
            f"com {destacar(str(misto.entrada_pix))} de entrada no Pix, o restante fica em "
            f"{misto.parcelas}x de {misto.valor_parcela} {cartao}"
        )
    return None


async def _preco_exato(
    ctx: ContextoFerramentas,
    estado: EstadoAtendimento,
    modelo: ModeloAparelho,
    item: ItemEstoque,
    parcelas: int | None = None,
    pedido: _Pedido = _Pedido(),
) -> dict[str, Any]:
    a_vista = await _a_vista(ctx, item.preco_pix)
    parcelamento = await _maior_parcelamento(ctx, item.preco_pix, parcelas)
    perfil = await ctx.config.obter_perfil(ctx.loja_id)
    garantia = None if perfil is None else texto_da_garantia(perfil.garantia)
    sem_juros = not (await _config_preco(ctx)).regras.repassa_taxa
    debito = await _debito(ctx, item.preco_pix)
    misto = (
        await _misto(ctx, item.preco_pix, pedido, parcelas)
        if pedido.forma == _FORMA_MISTO
        else None
    )
    pix_total = isinstance(misto, Dinheiro)
    misto_parcelado = misto if isinstance(misto, _Misto) else None
    da_forma = _texto_da_forma(pedido, debito, misto_parcelado, sem_juros)
    # um destaque so por mensagem: o valor da forma pedida, se houver; senao o a vista
    vista = str(a_vista) if da_forma is not None else destacar(str(a_vista))
    if _leve(estado):
        texto = "Esse" + _atributos(modelo, item).removeprefix("O")
        if garantia is not None:
            texto += f", com garantia ({garantia})"
        texto += f", fica {vista} no Pix"
        if da_forma is not None:
            texto += f"; {da_forma}"
        elif pix_total:
            texto += " (com esse valor de entrada, é só pagar tudo no Pix)"
        elif parcelamento is not None:
            texto += " ou " + _frase_parcelas(parcelamento, parcelas, True, sem_juros)
    else:
        texto = _atributos(modelo, item)
        if garantia is not None:
            texto += f", com garantia da loja ({garantia})"
        texto += f", sai por {vista} à vista no Pix"
        if da_forma is not None:
            texto += f"; {da_forma}"
        elif pix_total:
            texto += " (com esse valor de entrada, é só pagar tudo no Pix)"
        elif parcelamento is not None:
            texto += ", e parcelamos em " + _frase_parcelas(
                parcelamento, parcelas, False, sem_juros
            )
    texto += f". {_pergunta_final(estado)}"
    saida: dict[str, Any] = {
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
    if parcelamento is not None:
        saida["cartao"] = {
            "parcelas": parcelamento.parcelas,
            "valor_parcela": str(parcelamento.valor_parcela),
            "total": str(parcelamento.valor_parcela * parcelamento.parcelas),
            "sem_juros": sem_juros,
        }
    if debito is not None:
        saida["debito"] = {"valor": str(debito)}
    elif pedido.forma == _FORMA_DEBITO:
        saida["debito_recusado"] = _DEBITO_RECUSADO
    if pedido.forma == _FORMA_MISTO:
        if misto_parcelado is not None:
            saida["misto"] = {
                "entrada_pix": str(misto_parcelado.entrada_pix),
                "parcelas": misto_parcelado.parcelas,
                "valor_parcela": str(misto_parcelado.valor_parcela),
            }
        elif pix_total:
            saida["sugestao_pix_total"] = str(a_vista)
        else:
            saida["misto_recusado"] = _MISTO_RECUSADO
    return saida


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
        "valores (no primeiro pedido). Também responde juros e débito: `cartao` (parcelas, "
        "valor_parcela, total, sem_juros) e `debito.valor`; com `forma='misto'` devolve `misto` "
        "(entrada_pix, parcelas, valor_parcela) ou `misto_recusado`. Devolve o texto_pronto (frase "
        "com os pontos do aparelho, valor à vista, parcelamento máximo e a pergunta final): "
        "envie-o adaptando só o tom e o tratamento. Se o cliente pediu um número de parcelas, "
        "passe em `parcelas`: o valor sai "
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
            "forma": {
                "anyOf": [{"type": "string", "enum": ["debito", "misto"]}, {"type": "null"}],
                "description": (
                    "'debito' se ele perguntou do débito (ou do desconto no débito); 'misto' se "
                    "quer dividir o pagamento (parte no Pix, resto no cartão). null nos outros "
                    "casos."
                ),
            },
            "entrada_pct": {
                "type": ["integer", "null"],
                "description": (
                    "Só com forma='misto': percentual do preço pago de entrada no Pix "
                    "(metade = 50). Use este OU `entrada`."
                ),
            },
            "entrada": _txt(
                "Só com forma='misto': valor em reais da entrada no Pix, ex.: '2000'. "
                "Use este OU `entrada_pct`."
            ),
        }
    ),
    estrita=False,
)

FERRAMENTAS: list[Ferramenta] = [Ferramenta(_DEF_CONSULTAR_PRECO, _consultar_preco)]
