"""Ferramentas `recomendar_aparelho` e `sugerir_upgrade`: venda consultiva decidida pelo codigo.

`recomendar_aparelho`: com o orcamento (e o uso) do cliente o dominio escolhe o aparelho que mais se
aproxima do teto e os dois vizinhos de preco (um pouco acima, ate 15% alem do teto, e um pouco
abaixo); o codigo monta a lista em topicos e a IA so a envia, com uma pergunta so. Sem orcamento
pergunta o orcamento; se o cliente ja ignorou essa pergunta (spec 010) devolve 3 opcoes, com
preco, em vez de repetir: as mais em conta so se ele falou de preco baixo (spec 024).
Marca pedida (na fala ou na ficha): so itens dela; sem estoque da marca, o codigo pergunta se
aceita outra (`sem_marca`), sem listar outra marca. A marca do aparelho que ele ja tem ou da na
troca nao conta; duas marcas pedidas sem nada que as separe (`MarcaAmbigua`) viram a pergunta
pronta "Voce quer ver um iPhone ou um Samsung?" (`pedir_marca`), sem listar aparelho (SCRUM-139).
`sugerir_upgrade`: depois da primeira ficha, uma vez por conversa, calcula a proposta do degrau
acima na MESMA forma de pagamento (sem gravar) e devolve a diferenca.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.acordo import destacar
from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.proposta import montar_proposta
from app.application.llm import DefinicaoFerramenta
from app.domain.cores import cor_ao_cliente
from app.domain.estoque import Condicao, ItemEstoque
from app.domain.ficha import Ficha, pendencias
from app.domain.recomendacao import (
    Alternativa,
    MarcaAmbigua,
    Recomendacao,
    Upsell,
    candidato_de_upgrade,
    da_marca,
    formatar_orcamento,
    marca_desejada,
    pede_barato,
    recomendar,
    sugestoes_de_entrada,
)
from app.domain.repeticao import AssuntoPergunta
from app.domain.valores import Dinheiro

from ._comum import (
    Ferramenta,
    _condicao_esquema,
    _condicao_opcional,
    _nome_exibicao,
    _objeto,
    _Saida,
    valores_liberados_no_estado,
)
from .estoque import com_preco_a_vista, itens_da_loja
from .interesse import com_orcamento_e_uso, orcamento_esquema, uso_esquema

_PERGUNTA_ORCAMENTO = "Quanto você pretende investir no aparelho?"

_INSTRUCAO = (
    "Envie o texto_pronto ao cliente como está: uma lista em tópicos, uma opção por linha (a "
    "principal primeiro, depois a um pouco acima e a mais em conta), com o motivo, o valor à "
    "vista e uma pergunta só no fim. Pode adaptar ao tom e ao jeito do cliente só a frase de "
    "abertura, sem mudar valores, a ordem, os tópicos nem a pergunta, e sem fazer contas. Se "
    "acima_do_orcamento=true, o tópico já diz com honestidade que passa um pouco do que ele "
    "comentou. Quando ele escolher, chame registrar_interesse com o modelo (capacidade e cor) e "
    "depois consultar_estoque."
)
_INSTRUCAO_SO_PRINCIPAL = (
    "Envie o texto_pronto ao cliente: ele apresenta a opção com o motivo ligado ao uso, o valor "
    "à vista e uma pergunta só (se ele quer seguir). Pode adaptar o tom e o tratamento, mas não "
    "mude valores nem a pergunta do final. Quando ele escolher, chame registrar_interesse com o "
    "modelo (capacidade e cor) e depois consultar_estoque."
)
_INSTRUCAO_ENTRADA = (
    "O cliente não disse quanto quer investir: não pergunte o orçamento de novo. Envie o "
    "texto_pronto como está (opções do estoque, com o valor à vista no Pix) e siga a conversa "
    "com uma pergunta só no fim, sem fazer contas. Não as apresente como as mais baratas: ele "
    "não falou de preço. Quando ele escolher, chame registrar_interesse com o modelo (capacidade e "
    "cor) e depois consultar_estoque."
)
_INSTRUCAO_ENTRADA_BARATO = (
    "O cliente não disse quanto quer investir, mas pediu algo mais em conta: não pergunte o "
    "orçamento de novo. Envie o texto_pronto como está (as opções mais em conta do estoque, com "
    "o valor à vista no Pix) e siga a conversa com uma pergunta só no fim, sem fazer contas. "
    "Quando ele escolher, chame registrar_interesse com o modelo (capacidade e cor) e depois "
    "consultar_estoque."
)
_INSTRUCAO_SEM_MARCA = (
    "Envie o texto_pronto como está: a loja não tem a marca que o cliente pediu. Não ofereça "
    "nem cite aparelho de outra marca até ele dizer se aceita. Se aceitar, chame esta ferramenta "
    "de novo (ou consultar_estoque) com a marca que ele escolher."
)
_INSTRUCAO_PEDIR_MARCA = (
    "Envie o texto_pronto como está: o cliente citou mais de uma marca e o sistema não escolhe "
    "por ele. Não liste nem recomende aparelho antes da resposta. Quando ele disser a marca, "
    "chame esta ferramenta de novo."
)
_SEM_VALORES = (
    " Ainda não sabemos o nome do cliente, então a lista vai sem valores: não cite preço nem "
    "diferença de preço agora; os valores saem depois que ele escolher o aparelho e o nome for "
    "perguntado."
)
_MOTIVO_ENTRADA = "uma opção de entrada"
_AVISO_ACIMA = (
    "Nada do estoque cabe no orçamento do cliente ({orcamento}): este é o mais em conta que a "
    "loja tem. O texto_pronto já diz isso com honestidade, sem empurrar."
)


def _item_para_ia(item: ItemEstoque, motivo: str, com_preco: bool = True) -> dict[str, Any]:
    """Item para o LLM. `preco_pix` e o primeiro campo: o 1o valor "R$" do resultado e o dele.
    Sem o nome do cliente (`com_preco=False`, spec 048) a lista sai sem valor nenhum."""
    saida: dict[str, Any] = {
        **({"preco_pix": str(item.preco_pix)} if com_preco else {}),
        "sku": item.sku,
        "modelo": _nome_exibicao(item.modelo),
        "capacidade": str(item.capacidade),
        "cor": cor_ao_cliente(item.cor) if item.cor else item.cor,
        "condicao": item.condicao.value,
    }
    if item.condicao is Condicao.SEMINOVO:
        saida["bateria_pct"] = item.bateria_pct
    saida["motivo"] = motivo
    return saida


def _alternativa_para_ia(
    alt: Alternativa,
    principal: ItemEstoque,
    orcamento: Dinheiro,
    acima: bool,
    com_preco: bool = True,
) -> dict[str, Any]:
    saida = _item_para_ia(alt.item, alt.motivo, com_preco)
    if com_preco:
        diferenca = (
            alt.item.preco_pix - principal.preco_pix
            if acima
            else principal.preco_pix - alt.item.preco_pix
        )
        saida["diferenca"] = str(diferenca)
    if acima:
        saida["acima_do_orcamento"] = alt.item.preco_pix > orcamento
    return saida


def _descricao(item: ItemEstoque) -> str:
    """`iPhone 13 128GB seminovo (bateria em 88%)`."""
    texto = f"{_nome_exibicao(item.modelo)} {item.capacidade} {item.condicao.value}"
    if item.condicao is Condicao.SEMINOVO and item.bateria_pct is not None:
        texto += f" (bateria em {item.bateria_pct}%)"
    return texto


def _frase(motivo: str) -> str:
    return motivo[:1].upper() + motivo[1:]


def _topico(item: ItemEstoque, motivo: str, extra: str = "", com_preco: bool = True) -> str:
    por = f" por {destacar(str(item.preco_pix))} à vista no Pix" if com_preco else ""
    return f"• {_descricao(item)}{por}. {_frase(motivo)}{extra}."


def _texto_pronto(rec: Recomendacao, orcamento: Dinheiro, com_preco: bool = True) -> str:
    """A mensagem da recomendacao, montada pelo codigo, sem ponto e virgula.

    Com alternativas: uma lista em topicos (principal, um pouco acima, mais em conta), cada uma
    com o aparelho, o valor a vista em negrito (`*R$ x*`) e o motivo, e uma pergunta no fim. So o
    principal: uma frase. Os valores sao os da saida da ferramenta (nada e calculado pelo modelo).
    """
    principal = rec.principal
    preco = destacar(str(principal.preco_pix))
    sai_por = f", que sai por {preco} à vista no Pix" if com_preco else ""
    if rec.acima_do_orcamento:
        return (
            f"Dentro dos {formatar_orcamento(orcamento)} que você comentou não temos nada no "
            f"estoque agora. O mais em conta é o {_descricao(principal)}{sai_por}. "
            "Quer seguir com ele?"
        )
    if rec.acima is None and rec.abaixo is None:
        ele_sai = f"Ele sai por {preco} à vista no Pix. " if com_preco else ""
        return f"Eu indico o {_descricao(principal)}: {rec.motivo}. {ele_sai}Quer seguir com ele?"
    linhas = [
        f"Para os {formatar_orcamento(orcamento)} que você comentou, separei estas opções:",
        _topico(principal, rec.motivo, com_preco=com_preco),
    ]
    if rec.acima is not None:
        passa = rec.acima.item.preco_pix > orcamento
        extra = ", e passa um pouco do que você comentou" if passa else ""
        linhas.append(_topico(rec.acima.item, rec.acima.motivo, extra, com_preco))
    if rec.abaixo is not None:
        linhas.append(_topico(rec.abaixo.item, rec.abaixo.motivo, com_preco=com_preco))
    linhas.append("Qual delas você prefere?")
    return "\n".join(linhas)


def _conteudo(rec: Recomendacao, orcamento: Dinheiro, com_preco: bool = True) -> dict[str, Any]:
    conteudo: dict[str, Any] = {
        "status": "acima_do_orcamento" if rec.acima_do_orcamento else "ok",
        "principal": _item_para_ia(rec.principal, rec.motivo, com_preco),
    }
    if rec.acima is not None:
        conteudo["acima"] = _alternativa_para_ia(
            rec.acima, rec.principal, orcamento, True, com_preco
        )
    if rec.abaixo is not None:
        conteudo["abaixo"] = _alternativa_para_ia(
            rec.abaixo, rec.principal, orcamento, False, com_preco
        )
    if rec.acima_do_orcamento:
        conteudo["aviso"] = _AVISO_ACIMA.format(orcamento=formatar_orcamento(orcamento))
    conteudo["orcamento_max"] = formatar_orcamento(orcamento)
    conteudo["texto_pronto"] = _texto_pronto(rec, orcamento, com_preco)
    tem_lista = rec.acima is not None or rec.abaixo is not None
    conteudo["instrucao"] = _INSTRUCAO if tem_lista else _INSTRUCAO_SO_PRINCIPAL
    if not com_preco:
        conteudo["instrucao"] += _SEM_VALORES
    return conteudo


def _sugestao_de_entrada(
    itens: list[ItemEstoque],
    condicao: Condicao | None,
    marca: str | None,
    pediu_barato: bool,
    com_preco: bool = True,
) -> dict[str, Any]:
    """Sem orcamento: opcoes com preco em vez de perguntar o orcamento de novo (spec 010).

    So a marca pedida; "mais em conta" so se o cliente falou de preco baixo (spec 024). O codigo
    escolhe e monta o texto; a IA so o envia."""
    escolhidos = sugestoes_de_entrada(itens, condicao, marca, pediu_barato)
    if not escolhidos:
        return {
            "status": "sem_estoque",
            "mensagem": (
                "Não há aparelho disponível com esses critérios agora. Avise o cliente, sem "
                "citar valores, e ofereça chamar o vendedor."
            ),
        }
    abertura = (
        "Para começar, estas são as opções mais em conta que temos:"
        if pediu_barato
        else "Para começar, estas são algumas opções que temos:"
    )
    linhas = [abertura]
    linhas.extend(
        f"• {_descricao(i)}"
        + (f" por {destacar(str(i.preco_pix))} à vista no Pix." if com_preco else ".")
        for i in escolhidos
    )
    linhas.append("Qual delas você prefere?")
    return {
        "status": "sugestao_de_entrada",
        "opcoes": [_item_para_ia(i, _MOTIVO_ENTRADA, com_preco) for i in escolhidos],
        "texto_pronto": "\n".join(linhas),
        "instrucao": (_INSTRUCAO_ENTRADA_BARATO if pediu_barato else _INSTRUCAO_ENTRADA)
        + ("" if com_preco else _SEM_VALORES),
    }


def _marca_pedida(ficha: Ficha, ctx: ContextoFerramentas) -> str | MarcaAmbigua | None:
    """A marca que o cliente pediu: a da fala do turno ("um iPhone bom") ou a do modelo da ficha.

    `MarcaAmbigua`: ele citou duas marcas ("iPhone ou Samsung?") e o codigo nao escolhe."""
    if ctx.fala_do_cliente:
        achada = marca_desejada(ctx.fala_do_cliente)
        if achada is not None:
            return achada
    modelo = ficha.interesse.modelo
    return None if modelo is None else modelo.marca


def _pediu_barato(ficha: Ficha, ctx: ContextoFerramentas) -> bool:
    """O cliente falou de preco baixo neste turno (ou no uso que contou, "algo barato")?"""
    return any(t and pede_barato(t) for t in (ctx.fala_do_cliente, ficha.uso))


def _sem_a_marca(marca: str) -> dict[str, Any]:
    nome = _nome_da_marca(marca)
    return {
        "status": "sem_marca",
        "marca": marca,
        "texto_pronto": f"Não temos {nome} agora. Quer ver de outra marca?",
        "instrucao": _INSTRUCAO_SEM_MARCA,
    }


def _nome_da_marca(marca: str) -> str:
    return "iPhone" if marca == "Apple" else marca


def _pedir_marca(ambigua: MarcaAmbigua) -> dict[str, Any]:
    opcoes = " ou ".join(f"um {_nome_da_marca(m)}" for m in ambigua.marcas)
    return {
        "status": "pedir_marca",
        "marcas": list(ambigua.marcas),
        "texto_pronto": f"Você quer ver {opcoes}?",
        "instrucao": _INSTRUCAO_PEDIR_MARCA,
    }


async def _recomendar_aparelho(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    condicao = _condicao_opcional(entrada)
    ficha = com_orcamento_e_uso(estado.ficha, entrada)
    novo = replace(estado, ficha=ficha)
    orcamento = ficha.orcamento_max
    itens = await com_preco_a_vista(ctx, await itens_da_loja(ctx))
    com_preco = valores_liberados_no_estado(estado)  # sem o nome, so a lista (spec 048)
    marca = _marca_pedida(ficha, ctx)
    if isinstance(marca, MarcaAmbigua):
        return _Saida(_pedir_marca(marca), novo)  # pergunta qual; nao escolhe a primeira
    pediu_barato = _pediu_barato(ficha, ctx)
    if marca is not None and not da_marca([i for i in itens if i.disponivel], marca):
        return _Saida(_sem_a_marca(marca), novo)  # nao lista outra marca sem ele aceitar
    if orcamento is None:
        if AssuntoPergunta.ORCAMENTO.value in estado.perguntas_anteriores:
            # a IA perguntou o orcamento e o cliente nao deu valor: sugere em vez de repetir
            return _Saida(
                _sugestao_de_entrada(itens, condicao, marca, pediu_barato, com_preco), novo
            )
        return _Saida(
            {
                "status": "precisa_orcamento",
                "mensagem": (
                    "Ainda não sei o orçamento do cliente, então não indico nenhum aparelho. "
                    "Pergunte quanto ele pretende investir (sem citar valores) e chame esta "
                    "ferramenta de novo com a resposta."
                ),
                "proxima_pergunta": _PERGUNTA_ORCAMENTO,
            },
            novo,
        )
    rec = recomendar(itens, orcamento, ficha.uso, condicao, marca, pediu_barato)
    if rec is None:
        return _Saida(
            {
                "status": "sem_estoque",
                "mensagem": (
                    "Não há aparelho disponível com esses critérios agora. Avise o cliente, sem "
                    "citar valores, e ofereça chamar o vendedor."
                ),
            },
            novo,
        )
    return _Saida(_conteudo(rec, orcamento, com_preco), novo)


# --- sugerir_upgrade ------------------------------------------------------------------------


def _quanto_a_mais(antes: dict[str, Any], depois: dict[str, Any]) -> tuple[str, str]:
    """(diferenca, novo valor) na MESMA forma de pagamento, com os numeros da proposta."""
    if "valor_a_vista" in antes:
        dif = Dinheiro.de(depois["valor_a_vista"]) - Dinheiro.de(antes["valor_a_vista"])
        return _sinal(dif, "no Pix"), depois["valor_a_vista"]
    parcelas = int(depois.get("parcelas") or 1)
    if parcelas > 1:
        dif = Dinheiro.de(depois["valor_parcela"]) - Dinheiro.de(antes["valor_parcela"])
        return _sinal(dif, f"por parcela em {parcelas}x"), depois["valor_parcela"]
    onde = "no débito" if str(depois.get("rotulo", "")).startswith("Débito") else "no cartão em 1x"
    dif = Dinheiro.de(depois["total_pago"]) - Dinheiro.de(antes["total_pago"])
    return _sinal(dif, onde), depois["total_pago"]


def _sinal(diferenca: Dinheiro, onde: str) -> str:
    return f"{'+' if not diferenca.negativo else ''}{diferenca} {onde}"


def _recusa(motivo: str) -> ErroFerramenta:
    return ErroFerramenta(f"Não ofereça upgrade agora: {motivo}")


async def _sugerir_upgrade(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    if estado.upgrade_oferecido:
        raise _recusa("o upgrade já foi oferecido nesta conversa (só uma vez). Siga com a ficha.")
    if estado.confirmacao is None or pendencias(estado.ficha):
        raise _recusa(
            "só depois que a ficha de confirmação foi mostrada ao cliente. Chame "
            "calcular_proposta primeiro."
        )
    if estado.pedido_confirmado or estado.acordo is not None or estado.handoff_solicitado:
        raise _recusa("o cliente já confirmou o pedido (ou a conversa já passou ao vendedor).")
    ficha = estado.ficha
    sku = ficha.interesse.sku_estoque_confirmado
    assert sku is not None  # sem pendencias, o item esta confirmado
    atual = await ctx.estoque.obter(ctx.loja_id, sku)
    if atual is None or not atual.disponivel:
        raise ErroFerramenta(
            "O item da ficha não está mais disponível. Consulte o estoque de novo e confirme "
            "outra opção com o cliente."
        )
    candidato = await _candidato(ctx, estado, atual)
    if candidato is None:
        return _Saida(_sem_upgrade(), estado)
    item = candidato.item
    hipotetica = ficha.com_interesse(
        modelo=item.modelo,
        capacidade=item.capacidade,
        cor=item.cor,
        sku_estoque_confirmado=item.sku,
    )
    try:
        antes = (await montar_proposta(ctx, estado))["forma_escolhida"]
        depois = (await montar_proposta(ctx, replace(estado, ficha=hipotetica)))["forma_escolhida"]
    except ErroFerramenta:
        return _Saida(_sem_upgrade(), estado)  # o candidato saiu do estoque: nao oferece
    diferenca, novo_valor = _quanto_a_mais(antes, depois)
    upgrade = {
        "sku": item.sku,
        "modelo": _nome_exibicao(item.modelo),
        "capacidade": str(item.capacidade),
        "cor": cor_ao_cliente(item.cor) if item.cor else item.cor,
        "condicao": item.condicao.value,
        **({"bateria_pct": item.bateria_pct} if item.condicao is Condicao.SEMINOVO else {}),
        "tipo": candidato.tipo,
        "motivo": candidato.motivo,
        "forma_de_pagamento": depois["rotulo"],
        "diferenca": diferenca,
        "novo_valor": novo_valor,
    }
    conteudo = {
        "status": "ok",
        "upgrade": upgrade,
        "mensagem": (
            "Ofereça UMA vez, em duas frases, ligando o motivo ao que o cliente vai fazer com o "
            "aparelho e dizendo só a diferença (como veio), e pergunte se ele quer ver na ficha. "
            "Se aceitar: confirmar_item com o sku do upgrade e calcular_proposta (nova ficha). "
            "Se recusar, siga com a ficha atual sem insistir."
        ),
    }
    return _Saida(conteudo, replace(estado, upgrade_oferecido=True))


async def _candidato(
    ctx: ContextoFerramentas, estado: EstadoAtendimento, atual: ItemEstoque
) -> Upsell | None:
    """O degrau acima do item da ficha, com o valor a vista comparado ao orcamento."""
    todos = await itens_da_loja(ctx)
    por_sku = {i.sku: i for i in todos}
    mapeados = await com_preco_a_vista(ctx, todos)
    atual_av = (await com_preco_a_vista(ctx, [atual]))[0]
    achado = candidato_de_upgrade(mapeados, atual_av, estado.ficha.uso, estado.ficha.orcamento_max)
    if achado is None:
        return None
    return replace(achado, item=por_sku[achado.item.sku])


def _sem_upgrade() -> dict[str, Any]:
    return {
        "status": "ok",
        "upgrade": None,
        "mensagem": (
            "Não há uma opção melhor que caiba para este cliente. Siga com a ficha atual, sem "
            "falar de upgrade."
        ),
    }


_DEF_RECOMENDAR = DefinicaoFerramenta(
    nome="recomendar_aparelho",
    descricao=(
        "Indica o aparelho certo para o cliente que fala de orçamento ou de uso em vez de um "
        "modelo (ex.: 'um presente de até R$ 2.500, foto boa'). O sistema escolhe o aparelho "
        "que mais se aproxima do orçamento e mais duas opções (uma um pouco acima, até 15% além "
        "do orçamento, e uma mais em conta), com preço à vista no Pix e o motivo ligado ao uso, "
        "já em lista de tópicos no texto_pronto: envie a lista e faça uma pergunta só. Não "
        "pergunte o modelo antes. Registra o orçamento e o uso na ficha. Sem "
        "orçamento (nem na ficha) devolve a pergunta a fazer; se o cliente já ignorou essa "
        "pergunta (não deu valor), devolve 3 opções do estoque (as mais em conta só se ele pediu "
        "algo barato), com preço e texto_pronto, e você não pergunta o orçamento de novo. Só da "
        "marca que ele pediu; sem estoque dela (status sem_marca) envie o texto_pronto e não cite "
        "outra marca. "
        "Valores só desta ferramenta."
    ),
    esquema_json=_objeto(
        {
            "orcamento_max": orcamento_esquema(),
            "uso": uso_esquema(),
            "condicao": _condicao_esquema(),
        }
    ),
    estrita=False,
)

_DEF_SUGERIR_UPGRADE = DefinicaoFerramenta(
    nome="sugerir_upgrade",
    descricao=(
        "Depois que a ficha de confirmação foi mostrada, e UMA vez por conversa, procura um "
        "degrau acima do aparelho escolhido (mais armazenamento ou o modelo logo acima) que caiba "
        "no orçamento. Devolve a diferença já calculada na mesma forma de pagamento (ex.: '+R$ "
        "32,10 por parcela em 10x'), ou upgrade=null se não há opção. Antes da ficha, ou de "
        "novo, é recusada. Se o cliente aceitar: confirmar_item com o sku e calcular_proposta."
    ),
    esquema_json=_objeto({}),
    estrita=False,
)

FERRAMENTAS: list[Ferramenta] = [
    Ferramenta(_DEF_RECOMENDAR, _recomendar_aparelho),
    Ferramenta(_DEF_SUGERIR_UPGRADE, _sugerir_upgrade),
]
