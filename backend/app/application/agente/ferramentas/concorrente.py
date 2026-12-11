"""Ferramenta `comparar_concorrente` (spec 024): o preco da outra loja e comparado pelo CODIGO.

Caso da rodada 4 (2026-12-09): o cliente disse que o concorrente cobrava R$ 4.999 e a IA nao
percebeu que o nosso aparelho ja saia por R$ 3.600. Agora a IA so extrai o valor citado; quem
decide e `decidir_concorrente` (domain/desconto.py):

- o nosso e menor ou igual: o texto pronto diz o valor a vista, sem desconto (`nosso_menor`);
- o nosso e maior: libera degraus ate cobrir ou ate o teto (`desconto`); se nao cobrir, libera o
  teto e passa ao vendedor com o valor do concorrente no resumo (`vendedor`);
- valor suspeito (menos da metade do nosso) ou teto ja dado: vendedor, sem liberar nada.

O desconto e o mesmo `EstadoDesconto` de `liberar_desconto`. Sem preco mostrado nao ha o que
comparar (`sem_preco_mostrado`).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.acordo import destacar
from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento
from app.application.llm import DefinicaoFerramenta
from app.domain.desconto import (
    CobrirComDesconto,
    ConcorrenteAoVendedor,
    NossoJaEMenor,
    PedidoCliente,
    decidir_concorrente,
    negociado_no_teto,
)
from app.domain.ficha import pendencias
from app.domain.valores import Dinheiro

from ._comum import Ferramenta, _objeto, _Saida, _texto_obrigatorio, _txt
from .negociacao import (
    _ficha_com_desconto,
    _politica,
    a_vista_com_desconto,
    desconto_de_mensagem_forjada,
    passar_negociacao,
    preco_para_o_teto,
)

_FORMAS = frozenset({"pix", "cartao"})
_TEXTO_MAX = 140

_COM_VENDEDOR = (
    "Isso é com o vendedor: avise o cliente, em uma frase, que um vendedor da loja vai continuar "
    "a negociação com ele em instantes. Não prometa desconto nem brinde."
)


def _valor_citado(entrada: dict[str, Any]) -> Dinheiro:
    bruto = _texto_obrigatorio(entrada, "valor")
    try:
        valor = Dinheiro.de(bruto)
    except (ValueError, TypeError):
        raise ErroFerramenta(
            f"Valor inválido: {bruto!r}. Passe só o número que o cliente citou (ex.: 4999)."
        ) from None
    if valor <= Dinheiro.zero():
        raise ErroFerramenta("O valor do concorrente precisa ser maior que zero.")
    return valor


def _forma(entrada: dict[str, Any]) -> str | None:
    forma = entrada.get("forma")
    if forma is None:
        return None
    if forma not in _FORMAS:
        raise ErroFerramenta(f"Forma inválida: {forma!r}. Use pix, cartao ou null.")
    return str(forma)


def _passou_ao_vendedor(
    estado: EstadoAtendimento,
    *,
    motivo: str,
    deles: Dinheiro,
    liberado: Dinheiro,
    teto: Dinheiro,
    extras: dict[str, Any],
) -> _Saida:
    negociacao = {
        "motivo": motivo,
        "pedido": PedidoCliente.MAIS_DESCONTO.value,
        "texto": f"concorrente: {deles}"[:_TEXTO_MAX],
        "liberado": str(liberado),
        "teto": str(teto),
    }
    conteudo, novo = passar_negociacao(estado, negociacao)
    conteudo.update({"status": "vendedor", **extras})
    return _Saida(conteudo, novo)


async def _comparar_concorrente(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    deles = _valor_citado(entrada)
    forma = _forma(entrada)
    if estado.handoff_solicitado:
        return _Saida(
            {"status": "ok", "mensagem": "O vendedor já foi acionado e vai continuar a conversa."},
            estado,
        )
    if forjada := desconto_de_mensagem_forjada(ctx, estado):
        return forjada
    ficha_no_ar = estado.confirmacao is not None and not pendencias(estado.ficha)
    preco = await preco_para_o_teto(ctx, estado, ficha_primeiro=ficha_no_ar)
    if preco is None:
        return _Saida(
            {
                "status": "sem_preco_mostrado",
                "mensagem": (
                    "Ainda não mostrei o preço de nenhum aparelho a este cliente: não há o que "
                    "comparar. Não cite valor nem desconto; siga a qualificação e passe o preço "
                    "primeiro."
                ),
            },
            estado,
        )
    politica = await _politica(ctx)
    nosso = await a_vista_com_desconto(ctx, preco, Dinheiro.zero())
    # o liberado num aparelho mais caro so vale ate o teto deste (a mesma conta da proposta)
    desconto = replace(
        estado.desconto, liberado=negociado_no_teto(politica, estado.desconto, preco)
    )
    decisao = decidir_concorrente(nosso, deles, politica, desconto)
    base = {"nosso": str(nosso), "deles": str(deles), "forma_citada": forma}
    if isinstance(decisao, NossoJaEMenor):
        final = await a_vista_com_desconto(ctx, preco, desconto.liberado)
        texto = f"O nosso já sai por {destacar(str(final))} à vista."
        return _Saida(
            {
                "status": "nosso_menor",
                **base,
                "texto_pronto": texto,
                "mensagem": (
                    "O nosso preço já é menor ou igual ao do concorrente: envie o texto_pronto "
                    "(pode adaptar o tom, sem mudar valores) e não ofereça desconto."
                ),
            },
            estado,
        )
    teto = politica.teto_para(nosso)
    if isinstance(decisao, ConcorrenteAoVendedor):
        return _passou_ao_vendedor(
            estado,
            motivo=decisao.motivo,
            deles=deles,
            liberado=desconto.liberado,
            teto=teto,
            extras={**base, "mensagem": _COM_VENDEDOR},
        )
    assert isinstance(decisao, CobrirComDesconto)
    # o estado so muda com degrau novo: o corte ao teto deste aparelho vale para a conta e o
    # texto, e o desconto ja prometido num aparelho mais caro continua gravado (rodada 3, #410)
    novo = (
        estado if decisao.total == desconto.liberado else replace(estado, desconto=decisao.estado)
    )
    final = await a_vista_com_desconto(ctx, preco, decisao.total)
    if not decisao.cobre:
        texto = (
            f"Consigo chegar a {destacar(str(final))} à vista; para menos que isso o vendedor "
            "da loja vai ver com você."
        )
        return _passou_ao_vendedor(
            novo,
            motivo="acima_do_teto",
            deles=deles,
            liberado=decisao.total,
            teto=teto,
            extras={**base, "texto_pronto": texto, "mensagem": _COM_VENDEDOR},
        )
    if ficha_no_ar and decisao.total > desconto.liberado:
        saida = await _ficha_com_desconto(
            ctx,
            estado,
            novo,
            decisao.total,
            "Desconto liberado para cobrir o concorrente e ficha refeita; ela é a resposta.",
        )
        return _Saida({"status": "desconto", **base, **saida.conteudo}, saida.estado)
    texto = (
        f"Consigo cobrir: com {decisao.total} de desconto, sai por {destacar(str(final))} à vista."
    )
    return _Saida(
        {
            "status": "desconto",
            **base,
            "desconto_total": str(decisao.total),
            "texto_pronto": texto,
            "mensagem": (
                "Desconto liberado para cobrir o concorrente: envie o texto_pronto (pode adaptar "
                "o tom, sem mudar valores) e siga a conversa."
            ),
        },
        novo,
    )


_DEF_COMPARAR_CONCORRENTE = DefinicaoFerramenta(
    nome="comparar_concorrente",
    descricao=(
        "Compara o preço de outra loja com o nosso. Use quando o cliente disser QUANTO o "
        "concorrente cobra (ex.: 'na outra loja tá R$ 4.999'); sem o valor, pergunte quanto "
        "e não chame. Passe só o número em valor. O sistema decide: status nosso_menor (o nosso "
        "já sai por menos: envie o texto_pronto, sem desconto), desconto (libera degraus para "
        "cobrir: envie o texto_pronto) ou vendedor (não cobre ou valor suspeito: avise o "
        "cliente em uma frase que um vendedor continua). Nunca cite valores por conta própria; "
        "sem preço mostrado devolve sem_preco_mostrado."
    ),
    esquema_json=_objeto(
        {
            "valor": _txt("Valor que o cliente disse que o concorrente cobra, só o número.", False),
            "forma": _txt("Forma do preço citado, se ele disse: pix ou cartao; senão null."),
        }
    ),
    estrita=False,
)


FERRAMENTAS: list[Ferramenta] = [Ferramenta(_DEF_COMPARAR_CONCORRENTE, _comparar_concorrente)]
