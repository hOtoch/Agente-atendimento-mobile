"""Ferramenta `consultar_preco`: preco do aparelho (nao da troca) com texto pronto do codigo.

A regra de quando o preco sai e do dominio (`decidir_preco`, spec 023): o preco trava em modelo +
capacidade + data da compra (nunca libera por insistencia); condicao nao dita gera os dois precos
(novo primeiro); a cor so segura o valor quando as cores tem precos diferentes (pede, insiste uma
vez e depois sai a mais cara, citando a cor). Nao ha mais faixa "a partir de". Os valores saem de
`calcular_pagamento` (mesma conta da proposta, sem desconto nem troca): o LLM so repete o que a
ferramenta devolveu. O preco nunca sai sozinho: o texto pronto segue o metodo de vendas (atributos
+ a vista + parcelamento maximo + pergunta).

Saidas (`status`): `bloqueado` (falta capacidade ou data, com `proxima_pergunta`, sem valores),
`dois_precos` (novo e seminovo, novo primeiro), `pedir_cor` (lista de cores, sem valores) e `preco`.

Perguntas laterais de pagamento (#253): a saida traz `cartao` (parcela e total, `sem_juros`),
`debito` (valor pela regra da loja) e, com `forma="misto"`, `misto` (entrada no Pix sem desconto e
o resto parcelado) ou `misto_recusado`. Tudo vem de `calcular_pagamento`/`parcela_ate`/
`entrada_do_misto`: o LLM so repete o que a ferramenta devolveu.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from typing import Any

from app.application.agente.acordo import destacar
from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento, tom_da_resposta
from app.application.agente.proposta import garantia_do_item
from app.application.agente.troca_limite import limitar_ao_preco_de_venda
from app.application.config.modelos import ConfigPreco
from app.application.llm import DefinicaoFerramenta
from app.domain.catalogo import chave_cor
from app.domain.cores import (
    cor_ao_cliente,
    familia_da_cor,
    formatar_lista_cores,
    lista_de_cores,
    sem_cores_recusadas,
)
from app.domain.desconto import negociado_no_teto
from app.domain.estoque import Condicao, ItemEstoque, filtrar
from app.domain.ficha import Pendencia, pendencias
from app.domain.pagamento import (
    AvisoProposta,
    Debito,
    EntradaDoMistoInvalida,
    EntradaMaisCredito,
    PagamentoError,
    ParcelaAte,
    ParcelasInvalidas,
    PixDinheiro,
    RegraDebito,
    RegrasPreco,
    calcular_pagamento,
    entrada_do_misto,
    parcela_ate,
)
from app.domain.pergunta_pendente import pergunta_da_pendencia
from app.domain.preco_aparelho import (
    DoisPrecos,
    FaltaDado,
    PedirCor,
    PrecoExato,
    decidir_preco,
    pergunta_valor_troca,
)
from app.domain.preferencia import CampoPreferencia, sem_preferencia_em
from app.domain.registro import Registro
from app.domain.repeticao import AssuntoPergunta
from app.domain.troca import (
    AvaliacaoNaLoja,
    CondicaoParcial,
    TabelaTroca,
    avaliacao_fechada,
    estimar_troca,
)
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

_PERGUNTA_CAPACIDADE = "Qual capacidade de armazenamento você prefere?"

_ENVIAR = (
    "Envie o texto_pronto ao cliente: pode adaptar o tom e o tratamento, mas não mude valores, "
    "parcelas nem a pergunta do final. Não faça contas com os valores."
)
_USAR_COM_TROCA = (
    " O cliente já tem a troca avaliada: use SÓ os valores de `com_troca` (e o texto_pronto) em "
    "todo valor que disser, Pix e parcelas; nunca o preço do aparelho sem a troca."
)
_USAR_COM_DESCONTO = (
    " O cliente já tem desconto liberado (`desconto_aplicado`): todos os valores desta resposta já "
    "saem com ele; nunca use o preço de tabela sem o desconto."
)
_SEM_VALOR_DO_USADO = (
    " A loja não mostra o valor do aparelho da troca: diga só o valor final já descontado, sem "
    "citar quanto vale o usado (só se o cliente perguntar diretamente)."
)
_USAR_SEM_JUROS = (
    " Se ele perguntar até quantas vezes dá sem juros, responda com `cartao.frase_sem_juros`."
)
_BLOQUEADO_CAPACIDADE = (
    "Ainda não posso passar o valor: falta a capacidade. Faça a proxima_pergunta, sem citar "
    "valores nem faixas de preço; se o cliente pedir o preço de novo, explique em uma frase que "
    "precisa da capacidade para passar o valor certo."
)
_BLOQUEADO_DATA = (
    "Ainda não posso passar o valor: falta saber para quando é a compra. Faça a proxima_pergunta, "
    "sem citar valores; mesmo que o cliente peça o preço de novo, o valor só sai depois da data. "
    "Explique em uma frase que precisa disso para passar o valor certo. 'Ainda não sei' vale "
    "como resposta."
)
_ENVIAR_TEXTO_PRONTO = (
    "Envie o texto_pronto exatamente como está (a lista inclusive), sem acrescentar nem tirar "
    "valores, cores ou a pergunta do final. Não faça contas."
)
_ENVIAR_DOIS_PRECOS = (
    f"{_ENVIAR_TEXTO_PRONTO} Os dois valores saem juntos, o novo primeiro; nunca cite só um deles."
)
_ENVIAR_PEDIR_COR = (
    f"{_ENVIAR_TEXTO_PRONTO} A cor define o valor: não cite nenhum valor nem faixa de preço, e "
    "nunca escolha a cor pelo cliente."
)


def _faltas(itens: list[ItemEstoque]) -> list[str]:
    """O que falta para o produto estar definido: capacidade e condicao (a cor nao conta).

    Usada so por `registrar_usado` (diferenca da troca); o preco do aparelho decide por
    `decidir_preco`."""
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


def _atributos(modelo: ModeloAparelho, item: ItemEstoque, citar_cor: bool = True) -> str:
    texto = f"O {_descricao(modelo, [item])}"
    if item.cor and citar_cor:
        texto += f", na cor {item.cor}"
    if item.condicao is Condicao.SEMINOVO and item.bateria_pct is not None:
        texto += f", com bateria em {item.bateria_pct}%"
    return texto


async def _a_vista(
    ctx: ContextoFerramentas, preco: Dinheiro, desconto: Dinheiro | None = None
) -> Dinheiro:
    """Valor a vista no Pix: a mesma conta da proposta, sem troca (e sem desconto, se nao ha)."""
    config = await _config_preco(ctx)
    taxas = await ctx.config.obter_taxas(ctx.loja_id)
    zero = Dinheiro.zero()
    pix = PixDinheiro()
    return calcular_pagamento(preco, desconto or zero, zero, pix, config.regras, taxas).total_pago


async def _desconto_dado(
    ctx: ContextoFerramentas, estado: EstadoAtendimento, preco: Dinheiro
) -> Dinheiro:
    """O desconto ja liberado na conversa para o aparelho de `preco`, limitado ao teto dele (a
    mesma conta da proposta; spec 029: um novo pedido de preco sai com o desconto ja dado)."""
    if estado.desconto.liberado <= Dinheiro.zero():
        return Dinheiro.zero()
    return negociado_no_teto((await _config_preco(ctx)).politica, estado.desconto, preco)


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


_AVALIACAO_DO_USADO = (
    Pendencia.USADO_TELA,
    Pendencia.USADO_TRASEIRA,
    Pendencia.USADO_CARCACA,
    Pendencia.USADO_BATERIA,
)


def _pergunta_da_cor(cores: tuple[str, ...]) -> str:
    """'Qual cor você prefere: preto, azul ou branco?' (cor comum em minuscula; nome proprio, como
    'Desert Titanium', fica igual)."""
    nomes = [c.lower() if familia_da_cor(c) == c.lower() else c for c in cores]
    lista = nomes[0] if len(nomes) == 1 else ", ".join(nomes[:-1]) + f" ou {nomes[-1]}"
    return f"Qual cor você prefere: {lista}?"


def _pergunta_final(estado: EstadoAtendimento, perguntar_cor: tuple[str, ...] = ()) -> str:
    """Compromisso na mesma mensagem do preco (o preco nao e segurado). Com a avaliacao do usado
    pela metade (spec 016, caso de 2026-12-07), a proxima pergunta da avaliacao (a frase pronta
    do dominio). Depois, a cor, quando ela nao muda o preco e ainda nao foi escolhida (spec 029: uma
    pergunta por mensagem). Senao, a vista ou simulacao: o preco so sai com a data ja respondida
    (spec 023)."""
    faltando = next((p for p in pendencias(estado.ficha) if p in _AVALIACAO_DO_USADO), None)
    if faltando is not None and (frase := pergunta_da_pendencia(faltando)) is not None:
        return frase
    if perguntar_cor:
        return _pergunta_da_cor(perguntar_cor)
    return "Você prefere pagar à vista ou quer que eu faça uma simulação?"


def _pergunta_data(estado: EstadoAtendimento) -> str:
    return (
        "Pra quando você pensa em comprar?"
        if _leve(estado)
        else "Para quando você pensa em comprar?"
    )


def _data_dita(estado: EstadoAtendimento) -> bool:
    """A data esta na ficha ou o cliente disse que ainda nao sabe (conta como resposta)."""
    return (
        estado.ficha.data_prevista_compra is not None
        or CampoPreferencia.DATA_COMPRA in estado.ficha.interesse.sem_preferencia
    )


def _produto_confirmado(
    estado: EstadoAtendimento, modelo: ModeloAparelho, itens: list[ItemEstoque]
) -> ItemEstoque | None:
    interesse = estado.ficha.interesse
    if interesse.modelo != modelo or interesse.sku_estoque_confirmado is None:
        return None
    return next((i for i in itens if i.sku == interesse.sku_estoque_confirmado), None)


_FORMA_DEBITO = "debito"
_FORMA_MISTO = "misto"
_PARCELAS_SEM_JUROS_MIN = 2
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


def _data_respondida(estado: EstadoAtendimento, ctx: ContextoFerramentas) -> tuple[bool, bool]:
    """(respondida, dita agora): a data na ficha, "ainda nao sei" ja registrado, ou "ainda nao
    sei" dito nesta fala (solto, se a IA acabou de perguntar a data; senao, citando a data)."""
    if _data_dita(estado):
        return True, False
    fala = ctx.fala_do_cliente
    if fala:
        perguntou = AssuntoPergunta.DATA.value in estado.perguntas_anteriores
        if sem_preferencia_em(fala, CampoPreferencia.DATA_COMPRA, citando=not perguntou):
            return True, True
    return False, False


def _com_data_sem_saber(estado: EstadoAtendimento) -> EstadoAtendimento:
    interesse = estado.ficha.interesse
    ficha = estado.ficha.com_interesse(
        sem_preferencia=interesse.sem_preferencia | {CampoPreferencia.DATA_COMPRA}
    )
    return replace(estado, ficha=ficha)


def _chave_da_cor(item: ItemEstoque) -> str:
    return chave_cor(item.cor, item.modelo) or (item.cor or "").strip().lower()


def _cor_inexistente(cor: str | None, itens: list[ItemEstoque]) -> bool:
    """O cliente pediu uma cor e nenhum item dessa lista a tem."""
    if not cor:
        return False
    alvo = chave_cor(cor) or cor.strip().lower()
    return not any(_chave_da_cor(i) == alvo for i in itens)


def _citar_cor(
    item: ItemEstoque,
    itens: list[ItemEstoque],
    cor: str | None,
    *,
    assumida: bool,
    confirmado: bool,
) -> bool:
    """O texto cita a cor quando ela foi escolhida (ou assumida pela mais cara) ou e a unica; com
    cores no mesmo preco e sem escolha, citar uma so sugeriria que as outras custam diferente."""
    if confirmado or assumida:
        return True
    if cor and (chave_cor(cor) or cor.strip().lower()) == _chave_da_cor(item):
        return True
    do_mesmo = [i for i in itens if i.capacidade == item.capacidade and i.condicao == item.condicao]
    return len(lista_de_cores(do_mesmo)) <= 1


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
    cor: str | None = None
    cor_sem_preferencia = False
    if atual.modelo == modelo:
        capacidade = capacidade or atual.capacidade
        condicao = condicao or atual.condicao
        cor = atual.cor
        cor_sem_preferencia = CampoPreferencia.COR in atual.sem_preferencia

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

    itens = sem_cores_recusadas(itens, estado.cores_recusadas)
    data_respondida, data_dita_agora = _data_respondida(estado, ctx)
    if data_dita_agora:
        estado = _com_data_sem_saber(estado)

    # item confirmado: o aparelho esta inteiro definido (capacidade, condicao e cor)
    confirmado = _produto_confirmado(estado, modelo, itens)
    candidatos = itens if confirmado is None else [confirmado]
    if confirmado is not None:
        capacidade, condicao, cor = confirmado.capacidade, confirmado.condicao, confirmado.cor

    chave = _chave_da_consulta(modelo, capacidade, condicao)
    vezes = _vezes_da_cor(estado, chave)
    decisao = decidir_preco(
        candidatos,
        capacidade=capacidade,
        condicao=condicao,
        cor=cor,
        data_respondida=data_respondida,
        cor_sem_preferencia=cor_sem_preferencia,
        vezes_cor_pedida=vezes,
    )
    if isinstance(decisao, FaltaDado):
        return _Saida(_bloqueado(estado, decisao), estado)
    estado = replace(estado, vezes_cor_pedida=vezes, cor_pedida_para=chave)
    if isinstance(decisao, DoisPrecos):
        return _Saida(await _dois_precos(ctx, estado, modelo, itens, decisao, parcelas), estado)
    if isinstance(decisao, PedirCor):
        estado = replace(estado, vezes_cor_pedida=vezes + 1)
        saida = _pedir_cor(modelo, decisao, cor if _cor_inexistente(cor, candidatos) else None)
        return _Saida(saida, estado)
    return await _preco_decidido(
        ctx, estado, modelo, decisao, candidatos, cor, confirmado is not None, parcelas, pedido
    )


def _chave_da_consulta(
    modelo: ModeloAparelho, capacidade: Capacidade | None, condicao: Condicao | None
) -> str:
    return f"{_nome_exibicao(modelo)}|{capacidade or ''}|{condicao.value if condicao else ''}"


def _vezes_da_cor(estado: EstadoAtendimento, chave: str) -> int:
    """Quantas vezes a cor ja foi pedida para ESTA consulta (muda modelo, capacidade ou condicao:
    recomeca do zero)."""
    return estado.vezes_cor_pedida if estado.cor_pedida_para == chave else 0


def _bloqueado(estado: EstadoAtendimento, falta: FaltaDado) -> dict[str, Any]:
    if falta.dado == "capacidade":
        faltam, pergunta, mensagem = (
            [_FALTA_CAPACIDADE],
            _PERGUNTA_CAPACIDADE,
            _BLOQUEADO_CAPACIDADE,
        )
    else:
        faltam, pergunta, mensagem = ["data"], _pergunta_data(estado), _BLOQUEADO_DATA
    return {
        "status": "bloqueado",
        "bloqueado": True,
        "mensagem": mensagem,
        "faltam": faltam,
        "proxima_pergunta": pergunta,
    }


async def _preco_decidido(
    ctx: ContextoFerramentas,
    estado: EstadoAtendimento,
    modelo: ModeloAparelho,
    decisao: PrecoExato,
    itens: list[ItemEstoque],
    cor: str | None,
    confirmado: bool,
    parcelas: int | None,
    pedido: _Pedido,
) -> _Saida:
    item = decisao.item
    citar = _citar_cor(item, itens, cor, assumida=decisao.cor_assumida, confirmado=confirmado)
    saida = await _preco_exato(
        ctx, estado, modelo, item, parcelas, pedido, citar, decisao.perguntar_cor
    )
    mostrado = {"sku": item.sku, "preco_pix": str(item.preco_pix.valor)}
    return _Saida(saida, replace(estado, preco_mostrado=mostrado))


def _pedir_cor(
    modelo: ModeloAparelho, decisao: PedirCor, cor_inexistente: str | None
) -> dict[str, Any]:
    """Cores com precos diferentes e a cor nao escolhida: a lista inteira, sem nenhum valor."""
    lista = formatar_lista_cores(decisao.cores)
    if cor_inexistente is not None:
        nome = cor_ao_cliente(cor_inexistente)
        texto = (
            f"Não temos {nome} nessa versão, mas temos:\n{lista}\n"
            "O valor muda conforme a cor, então preciso que você escolha uma para te passar o "
            "valor exato. Qual prefere?"
        )
    elif decisao.insistencia:
        texto = (
            "Entendo que você quer o valor, mas cada cor tem um preço diferente e só consigo te "
            f"passar o valor exato com a cor escolhida. São essas:\n{lista}\nQual delas você "
            "prefere?"
        )
    else:
        texto = (
            "O valor muda conforme a cor, então preciso saber qual você prefere para te passar "
            f"o valor exato. Temos:\n{lista}\nQual cor você prefere?"
        )
    return {
        "status": "pedir_cor",
        "cores": list(decisao.cores),
        "insistencia": decisao.insistencia,
        "texto_pronto": texto,
        "mensagem": _ENVIAR_PEDIR_COR,
    }


@dataclass(frozen=True, slots=True)
class _Opcao:
    """Uma das duas condicoes: o que o cliente paga (com a troca, se avaliada) e o cartao."""

    item: ItemEstoque
    a_vista: Dinheiro
    parcelamento: ParcelaAte | None
    com_troca: _ComTroca | None
    desconto: Dinheiro = Dinheiro.zero()
    """O desconto ja dado que entrou nos valores (zero = nenhum)."""


async def _opcao(
    ctx: ContextoFerramentas, estado: EstadoAtendimento, item: ItemEstoque, parcelas: int | None
) -> _Opcao:
    desconto = await _desconto_dado(ctx, estado, item.preco_pix)
    com_troca = await _com_troca(ctx, estado, item.preco_pix, parcelas, desconto)
    if com_troca is not None:
        return _Opcao(item, com_troca.pix, com_troca.parcelamento, com_troca, desconto)
    return _Opcao(
        item,
        await _a_vista(ctx, item.preco_pix, desconto),
        await _maior_parcelamento(ctx, (item.preco_pix - desconto).nao_negativo(), parcelas),
        None,
        desconto,
    )


def _linha_da_opcao(
    rotulo: str, opcao: _Opcao, regras: RegrasPreco, parcelas: int | None, leve: bool
) -> str:
    item = opcao.item
    if item.condicao is Condicao.SEMINOVO and item.bateria_pct is not None:
        rotulo += f" (bateria em {item.bateria_pct}%)"
    if opcao.com_troca is not None and opcao.com_troca.cobre:
        return f"- {rotulo}: a troca cobre o valor do aparelho"
    linha = f"- {rotulo}: {opcao.a_vista} à vista no Pix"
    if opcao.parcelamento is not None:
        sem_juros = _sem_juros_em(regras, opcao.parcelamento.parcelas)
        linha += " ou " + _frase_parcelas(opcao.parcelamento, parcelas, leve, sem_juros)
    return linha


def _dados_da_opcao(opcao: _Opcao) -> dict[str, Any]:
    parcelamento = opcao.parcelamento
    return {
        "sku": opcao.item.sku,
        "preco_pix": str(opcao.a_vista),
        "parcelamento": (
            None
            if parcelamento is None
            else {
                "parcelas": parcelamento.parcelas,
                "valor_parcela": str(parcelamento.valor_parcela),
                "limitada_ao_maximo": parcelamento.limitada_ao_maximo,
            }
        ),
        **({"desconto_aplicado": str(opcao.desconto)} if opcao.desconto > Dinheiro.zero() else {}),
    }


async def _dois_precos(
    ctx: ContextoFerramentas,
    estado: EstadoAtendimento,
    modelo: ModeloAparelho,
    itens: list[ItemEstoque],
    decisao: DoisPrecos,
    parcelas: int | None,
) -> dict[str, Any]:
    """Condicao nao dita: os dois valores juntos, o novo primeiro, cada um com o parcelamento,
    e a pergunta de qual o cliente prefere. Sem destaque: um negrito so por mensagem."""
    novo = await _opcao(ctx, estado, decisao.novo, parcelas)
    seminovo = await _opcao(ctx, estado, decisao.seminovo, parcelas)
    regras = (await _config_preco(ctx)).regras
    leve = _leve(estado)
    capacidades = {decisao.novo.capacidade, decisao.seminovo.capacidade}
    descricao = _descricao(modelo, [i for i in itens if i.capacidade in capacidades])
    linhas = [
        _linha_da_opcao("Novo", novo, regras, parcelas, leve),
        _linha_da_opcao("Seminovo", seminovo, regras, parcelas, leve),
    ]
    texto = f"O {descricao} tem duas opções:\n" + "\n".join(linhas)
    com_troca = novo.com_troca or seminovo.com_troca
    if com_troca is not None and not com_troca.cobre:
        texto += f"\n{_capitalizar(com_troca.descricao)} já está descontada nos dois valores."
    if novo.desconto > Dinheiro.zero() and novo.desconto == seminovo.desconto:
        texto += f"\nOs dois valores já com o desconto de {novo.desconto}."
    elif novo.desconto > Dinheiro.zero() or seminovo.desconto > Dinheiro.zero():
        descontos = [
            f"{rotulo}: {o.desconto}"
            for rotulo, o in (("novo", novo), ("seminovo", seminovo))
            if o.desconto > Dinheiro.zero()
        ]
        texto += "\nValores já com o desconto de " + " e ".join(descontos) + "."
    texto += "\nQual você prefere, novo ou seminovo?"
    return {
        "status": "dois_precos",
        "novo": _dados_da_opcao(novo),
        "seminovo": _dados_da_opcao(seminovo),
        "texto_pronto": texto,
        "mensagem": _ENVIAR_DOIS_PRECOS,
    }


def _capitalizar(frase: str) -> str:
    return frase[:1].upper() + frase[1:]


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


def _sem_juros_ate(regras: RegrasPreco) -> int:
    """Ate quantas parcelas o cartao sai sem juros: sem repasse da taxa, todas; com repasse, o
    `sem_juros_ate` da loja (1 = a loja nao tem parcelamento sem juros)."""
    return regras.max_parcelas if not regras.repassa_taxa else regras.sem_juros_ate


def _sem_juros_em(regras: RegrasPreco, parcelas: int) -> bool:
    return not regras.repassa_taxa or (
        regras.sem_juros_ate >= _PARCELAS_SEM_JUROS_MIN and parcelas <= regras.sem_juros_ate
    )


async def _frase_sem_juros(
    ctx: ContextoFerramentas, regras: RegrasPreco, base: Dinheiro, debito_sem_taxa: bool
) -> str | None:
    """Resposta pronta de "ate quanto sem juros?": o N da loja com a parcela dele (sobre a base
    que o cliente paga) ou, sem parcelamento sem juros, a taxa do cartao e onde nao ha juros."""
    if regras.max_parcelas <= 1:
        return None
    ate = _sem_juros_ate(regras)
    if ate <= 1:
        onde = "Pix ou débito" if debito_sem_taxa else "Pix"
        return f"o cartão de crédito tem a taxa da maquininha; sem juros é no {onde}"
    parcelamento = await _maior_parcelamento(ctx, base, ate)
    if parcelamento is None:
        return None
    frase = f"sem juros em até {parcelamento.parcelas}x de {parcelamento.valor_parcela}"
    if regras.repassa_taxa and parcelamento.parcelas < regras.max_parcelas:
        frase += "; acima disso tem a taxa do cartão"
    return frase


def pode_dizer_o_valor_do_usado(tabela: TabelaTroca, ctx: ContextoFerramentas) -> bool:
    """Spec 028: com a opcao da loja desmarcada a IA nao diz o valor do usado por conta propria;
    so se o cliente perguntar diretamente quanto vale o aparelho dele (a fala deste turno)."""
    return tabela.mostrar_valor_troca or (
        ctx.fala_do_cliente is not None and pergunta_valor_troca(ctx.fala_do_cliente)
    )


@dataclass(frozen=True, slots=True)
class TrocaAvaliada:
    """A troca ja avaliada (avaliacao fechada pela ficha), limitada aos tetos do dominio."""

    valor: Dinheiro
    limitada: bool
    """A tabela valia mais que o menor preco de venda do modelo ou que o aparelho desejado."""
    mostrar: bool
    """A IA pode dizer o valor do usado (opcao da loja ou o cliente perguntou; spec 028)."""
    aparelho: str
    """O usado do cliente ("iPhone 12"), para a frase "a troca do seu iPhone 12" sem o valor."""

    @property
    def descricao(self) -> str:
        """Como o texto cita a troca: "a troca de R$ 1.050,00" ou, sem o valor, "a troca do X"."""
        return f"a troca de {self.valor}" if self.mostrar else f"a troca do seu {self.aparelho}"


async def troca_avaliada(
    ctx: ContextoFerramentas, estado: EstadoAtendimento, preco_desejado: Dinheiro
) -> TrocaAvaliada | None:
    """A troca do cliente quando a avaliacao esta fechada, ja limitada ao menor preco de venda do
    modelo dele e ao preco do aparelho desejado (`preco_desejado`; spec 029). None = sem troca."""
    ficha = estado.ficha
    u = ficha.usado
    if ficha.tem_troca is not True or not avaliacao_fechada(u):
        return None
    if u.modelo is None or u.capacidade is None:
        return None
    tabela = await ctx.config.obter_troca(ctx.loja_id)
    avaliacao = estimar_troca(
        tabela,
        u.modelo,
        u.capacidade,
        CondicaoParcial(
            tela_danificada=u.tela_danificada,
            traseira_danificada=u.traseira_danificada,
            carcaca_marcada=u.carcaca_marcada,
            bateria_pct=u.bateria_pct,
            camera_ok=u.camera_ok,
            outros_defeitos=u.outros_defeitos,
            peca_trocada=u.peca_trocada,
        ),
    )
    if isinstance(avaliacao, AvaliacaoNaLoja):
        return None
    valor, limitada = await limitar_ao_preco_de_venda(
        ctx, u.modelo, u.capacidade, avaliacao.valor, preco_desejado
    )
    return TrocaAvaliada(
        valor,
        limitada,
        mostrar=pode_dizer_o_valor_do_usado(tabela, ctx),
        aparelho=_nome_exibicao(u.modelo),
    )


@dataclass(frozen=True, slots=True)
class _ComTroca:
    """O preco com a troca ja avaliada (e o desconto ja dado): a mesma conta de
    `registrar_usado.diferenca` (preco - desconto - troca, Pix pela regra da loja, cartao pela
    maior taxa)."""

    troca: Dinheiro
    pix: Dinheiro
    base: Dinheiro
    cobre: bool
    parcelamento: ParcelaAte | None
    limitada: bool = False
    """A tabela valia mais que o menor preco de venda do modelo: a troca foi limitada a ele."""
    mostrar: bool = True
    """A IA pode dizer o valor do usado (opcao da loja ou o cliente perguntou; spec 028)."""
    aparelho: str = ""
    """O usado do cliente ("iPhone 12"), para a frase "a troca do seu iPhone 12" sem o valor."""

    @property
    def descricao(self) -> str:
        """Como o texto cita a troca: "a troca de R$ 1.050,00" ou, sem o valor, "a troca do X"."""
        return f"a troca de {self.troca}" if self.mostrar else f"a troca do seu {self.aparelho}"


async def _com_troca(
    ctx: ContextoFerramentas,
    estado: EstadoAtendimento,
    preco: Dinheiro,
    parcelas: int | None,
    desconto: Dinheiro | None = None,
) -> _ComTroca | None:
    avaliada = await troca_avaliada(ctx, estado, preco)
    if avaliada is None:
        return None
    config = await _config_preco(ctx)
    taxas = await ctx.config.obter_taxas(ctx.loja_id)
    desconto = desconto or Dinheiro.zero()
    pix = calcular_pagamento(preco, desconto, avaliada.valor, PixDinheiro(), config.regras, taxas)
    base = (preco - desconto - avaliada.valor).nao_negativo()
    cobre = pix.aviso is AvisoProposta.TROCA_COBRE_O_VALOR or base.zerado
    parcelamento = None if cobre else await _maior_parcelamento(ctx, base, parcelas)
    return _ComTroca(
        avaliada.valor,
        pix.total_pago,
        base,
        cobre,
        parcelamento,
        avaliada.limitada,
        mostrar=avaliada.mostrar,
        aparelho=avaliada.aparelho,
    )


async def _preco_exato(
    ctx: ContextoFerramentas,
    estado: EstadoAtendimento,
    modelo: ModeloAparelho,
    item: ItemEstoque,
    parcelas: int | None = None,
    pedido: _Pedido = _Pedido(),
    citar_cor: bool = True,
    perguntar_cor: tuple[str, ...] = (),
) -> dict[str, Any]:
    desconto = await _desconto_dado(ctx, estado, item.preco_pix)
    com_troca = await _com_troca(ctx, estado, item.preco_pix, parcelas, desconto)
    # o que o cliente paga de fato: com a troca avaliada e o desconto ja dado, o preco ja sai sem
    # eles (spec 029)
    base = (item.preco_pix - desconto).nao_negativo() if com_troca is None else com_troca.base
    a_vista = await _a_vista(ctx, item.preco_pix, desconto) if com_troca is None else com_troca.pix
    parcelamento = (
        await _maior_parcelamento(ctx, base, parcelas)
        if com_troca is None
        else com_troca.parcelamento
    )
    perfil = await ctx.config.obter_perfil(ctx.loja_id)
    garantia = garantia_do_item(perfil, item.condicao)
    regras = (await _config_preco(ctx)).regras
    sem_juros = parcelamento is not None and _sem_juros_em(regras, parcelamento.parcelas)
    debito = await _debito(ctx, base)
    misto = await _misto(ctx, base, pedido, parcelas) if pedido.forma == _FORMA_MISTO else None
    pix_total = isinstance(misto, Dinheiro)
    misto_parcelado = misto if isinstance(misto, _Misto) else None
    sem_juros_misto = misto_parcelado is not None and _sem_juros_em(
        regras, misto_parcelado.parcelas
    )
    da_forma = _texto_da_forma(pedido, debito, misto_parcelado, sem_juros_misto)
    # um destaque so por mensagem: o valor da forma pedida, se houver; senao o a vista
    vista = str(a_vista) if da_forma is not None else destacar(str(a_vista))
    if com_troca is not None and com_troca.cobre:
        texto = (
            f"{_atributos(modelo, item, citar_cor)}. {_capitalizar(com_troca.descricao)} cobre o "
            "valor do aparelho, então não sobra diferença a pagar; a loja confirma o fechamento"
        )
    elif _leve(estado):
        texto = "Esse" + _atributos(modelo, item, citar_cor).removeprefix("O")
        if garantia is not None:
            texto += f", com garantia ({garantia})"
        texto += ", com a troca, fica" if com_troca is not None else ", fica"
        texto += f" {vista} no Pix"
        if da_forma is not None:
            texto += f"; {da_forma}"
        elif pix_total:
            texto += " (com esse valor de entrada, é só pagar tudo no Pix)"
        elif parcelamento is not None:
            texto += " ou " + _frase_parcelas(parcelamento, parcelas, True, sem_juros)
    else:
        texto = _atributos(modelo, item, citar_cor)
        if garantia is not None:
            texto += f", com garantia da loja ({garantia})"
        texto += ", com a troca, sai por" if com_troca is not None else ", sai por"
        texto += f" {vista} à vista no Pix"
        if da_forma is not None:
            texto += f"; {da_forma}"
        elif pix_total:
            texto += " (com esse valor de entrada, é só pagar tudo no Pix)"
        elif parcelamento is not None:
            texto += ", e parcelamos em " + _frase_parcelas(
                parcelamento, parcelas, False, sem_juros
            )
    if com_troca is not None and not com_troca.cobre:
        texto += f". {_capitalizar(com_troca.descricao)} já está descontada"
    if desconto > Dinheiro.zero() and not (com_troca is not None and com_troca.cobre):
        texto += f". Tudo já com o desconto de {desconto}"
    texto += f". {_pergunta_final(estado, perguntar_cor)}"
    mensagem = _ENVIAR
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
    }
    if desconto > Dinheiro.zero():
        saida["desconto_aplicado"] = str(desconto)
        mensagem += _USAR_COM_DESCONTO
    if com_troca is not None:
        saida["preco_pix_sem_troca"] = str(await _a_vista(ctx, item.preco_pix, desconto))
        # o preco cheio com a parcela dele: a parcela com troca nunca fica colada no preco sem troca
        cheio = await _maior_parcelamento(ctx, (item.preco_pix - desconto).nao_negativo(), parcelas)
        saida["sem_troca"] = {
            "pix": saida["preco_pix_sem_troca"],
            "parcelas": (
                None
                if cheio is None
                else {
                    "parcelas": cheio.parcelas,
                    "valor_parcela": str(cheio.valor_parcela),
                    "total": str(cheio.valor_parcela * cheio.parcelas),
                    "limitada_ao_maximo": cheio.limitada_ao_maximo,
                }
            ),
        }
        saida["com_troca"] = {
            **({"troca": str(com_troca.troca)} if com_troca.mostrar else {}),
            "pix": str(com_troca.pix),
            "parcelas": (
                None
                if com_troca.parcelamento is None
                else {
                    "parcelas": com_troca.parcelamento.parcelas,
                    "valor_parcela": str(com_troca.parcelamento.valor_parcela),
                    "total": str(
                        com_troca.parcelamento.valor_parcela * com_troca.parcelamento.parcelas
                    ),
                    "limitada_ao_maximo": com_troca.parcelamento.limitada_ao_maximo,
                }
            ),
            "troca_cobre_o_aparelho": com_troca.cobre,
        }
        if com_troca.limitada:
            saida["com_troca"]["limitada_ao_preco_de_venda"] = True
        mensagem += _USAR_COM_TROCA
        if not com_troca.mostrar:
            mensagem += _SEM_VALOR_DO_USADO
    if parcelamento is not None:
        saida["cartao"] = {
            "parcelas": parcelamento.parcelas,
            "valor_parcela": str(parcelamento.valor_parcela),
            "total": str(parcelamento.valor_parcela * parcelamento.parcelas),
            "sem_juros": sem_juros,
            "sem_juros_ate": _sem_juros_ate(regras),
        }
        frase = await _frase_sem_juros(
            ctx,
            regras,
            base,
            debito_sem_taxa=debito is not None
            and regras.regra_debito in (RegraDebito.NORMAL, RegraDebito.DESCONTO),
        )
        if frase is not None:
            saida["cartao"]["frase_sem_juros"] = frase
            mensagem += _USAR_SEM_JUROS
    saida["mensagem"] = mensagem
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


_DEF_CONSULTAR_PRECO = DefinicaoFerramenta(
    nome="consultar_preco",
    descricao=(
        "Preço do APARELHO (não da troca) com texto pronto. Chame quando o cliente pedir preço, "
        "com o que ele já disse (modelo, capacidade, condição). O sistema decide e devolve um "
        "`status`: `bloqueado` (falta a capacidade ou a data da compra: faça a "
        "`proxima_pergunta`, sem valores; o valor só sai depois, por mais que ele peça), "
        "`dois_precos` (condição não dita: novo e seminovo juntos, o novo primeiro), `pedir_cor` "
        "(as cores têm preços diferentes: envie a lista, sem valores) ou `preco`. Envie o "
        "`texto_pronto` como veio. Com a troca já avaliada (todas as perguntas do aparelho "
        "respondidas) devolve também `com_troca` (troca, pix e parcelas já com a troca "
        "descontada): são os únicos valores a dizer. Também responde juros e débito: `cartao` "
        "(parcelas, valor_parcela, total, sem_juros, sem_juros_ate, frase_sem_juros: a resposta "
        "de \"até quanto sem juros?\") e `debito.valor`; com `forma='misto'` devolve `misto` "
        "(entrada_pix, parcelas, valor_parcela) ou `misto_recusado`. Com `preco`, o texto_pronto "
        "traz os pontos do aparelho, o valor à vista, o parcelamento máximo e a pergunta final. "
        "Se o cliente pediu um número de parcelas, "
        "passe em `parcelas`: o valor sai "
        'pela maior taxa ("Nx de até R$ X"), sem perguntar a bandeira. Valores só desta '
        "ferramenta e de calcular_proposta; nunca faça contas. O valor da troca avaliada sai em "
        "`com_troca` e, com a ficha completa, em calcular_proposta."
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
