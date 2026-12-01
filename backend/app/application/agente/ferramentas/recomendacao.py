"""Ferramentas `recomendar_aparelho` e `sugerir_upgrade`: venda consultiva decidida pelo codigo.

`recomendar_aparelho`: com o orcamento (e o uso) do cliente o dominio escolhe UM aparelho dentro do
teto e UM upsell justificado; a IA so apresenta as duas opcoes com o motivo ligado ao uso e faz uma
pergunta so. `sugerir_upgrade`: depois da primeira ficha, uma vez por conversa, calcula a proposta
do degrau acima na MESMA forma de pagamento (sem gravar) e devolve a diferenca.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.proposta import montar_proposta
from app.application.llm import DefinicaoFerramenta
from app.domain.estoque import Condicao, ItemEstoque
from app.domain.ficha import pendencias
from app.domain.recomendacao import (
    Recomendacao,
    Upsell,
    candidato_de_upgrade,
    formatar_orcamento,
    recomendar,
)
from app.domain.valores import Dinheiro

from ._comum import (
    Ferramenta,
    _condicao_esquema,
    _condicao_opcional,
    _nome_exibicao,
    _objeto,
    _Saida,
)
from .estoque import com_preco_a_vista, itens_da_loja
from .interesse import com_orcamento_e_uso, orcamento_esquema, uso_esquema

_PERGUNTA_ORCAMENTO = "Quanto você pretende investir no aparelho?"

_INSTRUCAO = (
    "Apresente as duas opções em poucas frases, cada uma com o motivo ligado ao que o cliente "
    "vai fazer com o aparelho (use o motivo de cada uma, com as suas palavras), e termine com "
    "uma pergunta só (qual ele prefere). Valores só os daqui, nunca faça contas. Se o upsell "
    "tem acima_do_orcamento=true, diga com honestidade que passa um pouco do que ele comentou. "
    "Quando ele escolher, chame registrar_interesse com o modelo (capacidade e cor) e depois "
    "consultar_estoque."
)
_INSTRUCAO_SO_PRINCIPAL = (
    "Apresente a opção em poucas frases, com o motivo ligado ao que o cliente vai fazer com o "
    "aparelho, e termine com uma pergunta só (se ele quer seguir). Valores só os daqui. Quando "
    "ele escolher, chame registrar_interesse com o modelo (capacidade e cor) e depois "
    "consultar_estoque."
)
_AVISO_ACIMA = (
    "Nada do estoque cabe no orçamento do cliente ({orcamento}): este é o mais em conta que a "
    "loja tem. Diga isso com honestidade antes de falar do aparelho e do valor, sem empurrar."
)


def _item_para_ia(item: ItemEstoque, motivo: str) -> dict[str, Any]:
    """Item para o LLM. `preco_pix` e o primeiro campo: o 1o valor "R$" do resultado e o dele."""
    saida: dict[str, Any] = {
        "preco_pix": str(item.preco_pix),
        "sku": item.sku,
        "modelo": _nome_exibicao(item.modelo),
        "capacidade": str(item.capacidade),
        "cor": item.cor,
        "condicao": item.condicao.value,
    }
    if item.condicao is Condicao.SEMINOVO:
        saida["bateria_pct"] = item.bateria_pct
    saida["motivo"] = motivo
    return saida


def _upsell_para_ia(upsell: Upsell, orcamento: Dinheiro) -> dict[str, Any]:
    return {
        **_item_para_ia(upsell.item, upsell.motivo),
        "tipo": upsell.tipo,
        "acima_do_orcamento": upsell.item.preco_pix > orcamento,
    }


def _conteudo(rec: Recomendacao, orcamento: Dinheiro) -> dict[str, Any]:
    conteudo: dict[str, Any] = {
        "status": "acima_do_orcamento" if rec.acima_do_orcamento else "ok",
        "principal": _item_para_ia(rec.principal, rec.motivo),
    }
    if rec.upsell is not None:
        conteudo["upsell"] = _upsell_para_ia(rec.upsell, orcamento)
    if rec.acima_do_orcamento:
        conteudo["aviso"] = _AVISO_ACIMA.format(orcamento=formatar_orcamento(orcamento))
    conteudo["orcamento_max"] = formatar_orcamento(orcamento)
    conteudo["instrucao"] = _INSTRUCAO if rec.upsell is not None else _INSTRUCAO_SO_PRINCIPAL
    return conteudo


async def _recomendar_aparelho(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    condicao = _condicao_opcional(entrada)
    ficha = com_orcamento_e_uso(estado.ficha, entrada)
    novo = replace(estado, ficha=ficha)
    orcamento = ficha.orcamento_max
    if orcamento is None:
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
    itens = await com_preco_a_vista(ctx, await itens_da_loja(ctx))
    rec = recomendar(itens, orcamento, ficha.uso, condicao)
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
    return _Saida(_conteudo(rec, orcamento), novo)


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
        "cor": item.cor,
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
        "modelo (ex.: 'um presente de até R$ 2.500, foto boa'). O sistema escolhe UM aparelho "
        "dentro do orçamento e UM upsell justificado (mesma marca, até 25% acima, com estoque), "
        "com preço à vista no Pix e o motivo ligado ao uso: apresente as duas opções e faça uma "
        "pergunta só. Não pergunte o modelo antes. Registra o orçamento e o uso na ficha. Sem "
        "orçamento (nem na ficha) devolve a pergunta a fazer. Valores só desta ferramenta."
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
