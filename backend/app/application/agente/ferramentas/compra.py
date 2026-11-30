"""Ferramenta `registrar_compra`."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Any

from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.pergunta_pagamento import (
    ROTULOS_INSTRUCAO,
    rotulos_aceitos,
)
from app.application.llm import DefinicaoFerramenta
from app.domain.ficha import TipoPagamento
from app.domain.valores import Bandeira, Dinheiro

from ._comum import (
    _TIPOS_PAGAMENTO,
    Ferramenta,
    _int_opcional,
    _objeto,
    _Saida,
    _situacao,
    _texto_opcional,
    _txt,
)


def _normalizar_pagamento(
    tipo: TipoPagamento | None,
    parcelas: int | None,
    bandeira: Bandeira | None,
    entrada: Dinheiro | None,
) -> dict[str, Any]:
    """Descarta campos que nao se aplicam ao tipo (ex.: parcelas no Pix)."""
    if tipo is TipoPagamento.PIX:
        parcelas = bandeira = entrada = None
    elif tipo is TipoPagamento.DEBITO:
        parcelas = entrada = None
    elif tipo is TipoPagamento.CREDITO:
        entrada = None
    return {"tipo": tipo, "parcelas": parcelas, "bandeira": bandeira, "entrada": entrada}


async def _exigir_forma_aceita(tipo: TipoPagamento, ctx: ContextoFerramentas) -> None:
    """O dominio decide: forma desligada pela loja e recusada, e o erro lista as aceitas."""
    formas = (await ctx.config.obter_pagamento(ctx.loja_id)).formas
    if formas.aceita(tipo):
        return
    aceitas = rotulos_aceitos(formas)
    if aceitas:
        oferta = f"Formas aceitas: {', '.join(aceitas)}. Peça ao cliente para escolher uma delas."
    else:
        oferta = "A loja não tem forma de pagamento configurada. Chame o vendedor."
    raise ErroFerramenta(
        f"A loja não aceita {ROTULOS_INSTRUCAO[tipo]} como forma de pagamento. {oferta}",
        formas_aceitas=[t.value for t in formas.tipos()],
    )


async def _registrar_compra(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    ficha = estado.ficha

    data: date | None = None
    texto_data = _texto_opcional(entrada, "data_prevista")
    if texto_data is not None:
        try:
            data = date.fromisoformat(texto_data)
        except ValueError:
            raise ErroFerramenta(
                f"Data inválida: {texto_data!r}. "
                "Use o formato AAAA-MM-DD (converta o que o cliente disse)."
            ) from None
        if data < ctx.hoje:
            raise ErroFerramenta(
                "Essa data já passou. Pergunte ao cliente quando ele pretende comprar."
            )

    tipo: TipoPagamento | None = None
    texto_tipo = _texto_opcional(entrada, "tipo_pagamento")
    if texto_tipo is not None:
        try:
            tipo = TipoPagamento(texto_tipo.lower())
        except ValueError:
            validos = ", ".join(t.value for t in TipoPagamento)
            raise ErroFerramenta(
                f"Tipo de pagamento inválido: {texto_tipo!r}. Use um de: {validos}."
            ) from None

    parcelas = _int_opcional(entrada, "parcelas")
    if parcelas is not None and parcelas < 1:
        raise ErroFerramenta("O número de parcelas deve ser pelo menos 1.")

    bandeira: Bandeira | None = None
    texto_bandeira = _texto_opcional(entrada, "bandeira")
    if texto_bandeira is not None:
        try:
            bandeira = Bandeira.parse(texto_bandeira)
        except ValueError:
            validas = ", ".join(b.value for b in Bandeira)
            raise ErroFerramenta(
                f"Bandeira desconhecida: {texto_bandeira!r}. Bandeiras aceitas: {validas}."
            ) from None

    valor_entrada: Dinheiro | None = None
    bruto = entrada.get("entrada")
    if bruto is not None:
        if isinstance(bruto, bool) or not isinstance(bruto, str | int):
            raise ErroFerramenta("O campo 'entrada' deve ser um valor em reais (texto).")
        try:
            valor_entrada = Dinheiro.de(bruto)
        except ValueError:
            raise ErroFerramenta(f"Valor de entrada inválido: {bruto!r}.") from None
        if valor_entrada.negativo:
            raise ErroFerramenta("A entrada não pode ser negativa.")

    if tipo is not None:
        await _exigir_forma_aceita(tipo, ctx)

    atual = ficha.pagamento
    tipo_efetivo = tipo or atual.tipo
    if parcelas is not None or tipo_efetivo is TipoPagamento.ENTRADA_MAIS_CREDITO:
        preco = await ctx.config.obter_preco(ctx.loja_id)
        if preco is None:
            raise ErroFerramenta("A loja ainda não definiu as regras de preço. Chame o vendedor.")
        if parcelas is not None and parcelas > preco.regras.max_parcelas:
            raise ErroFerramenta(
                f"A loja parcela em no máximo {preco.regras.max_parcelas}x. "
                "Peça ao cliente outra quantidade."
            )
        if (
            tipo_efetivo is TipoPagamento.ENTRADA_MAIS_CREDITO
            and not preco.regras.aceita_entrada_mais_cartao
        ):
            raise ErroFerramenta("A loja não aceita entrada mais parcelas no cartão.")

    if data is not None:
        ficha = ficha.com(data_prevista_compra=data)
    ficha = ficha.com_pagamento(
        **_normalizar_pagamento(
            tipo_efetivo,
            parcelas if parcelas is not None else atual.parcelas,
            bandeira or atual.bandeira,
            valor_entrada if valor_entrada is not None else atual.entrada,
        )
    )
    return _Saida({"status": "ok", **_situacao(ficha)}, replace(estado, ficha=ficha))


_DEF_REGISTRAR_COMPRA = DefinicaoFerramenta(
    nome="registrar_compra",
    descricao=(
        "Registra na ficha a data prevista da compra e a forma de pagamento. Pode ser chamada "
        "aos poucos; use null no que ainda não foi dito. data_prevista em AAAA-MM-DD (não pode "
        "ser no passado). tipo_pagamento: pix, debito, credito ou entrada_mais_credito. "
        "Parcelas respeitam o máximo da loja; devolve erro amigável se algo for inválido."
    ),
    esquema_json=_objeto(
        {
            "data_prevista": _txt("Quando pretende comprar, AAAA-MM-DD; null se não informada."),
            # Enum anulavel vai em anyOf: a API recusa `enum` com `type` em lista.
            "tipo_pagamento": {
                "anyOf": [{"type": "string", "enum": _TIPOS_PAGAMENTO}, {"type": "null"}],
                "description": "Forma de pagamento; null se não informada.",
            },
            "parcelas": {
                "type": ["integer", "null"],
                "description": "Número de parcelas no cartão; null se não se aplica.",
            },
            "bandeira": _txt("Bandeira do cartão (Mastercard, Visa, Elo...); null se não dita."),
            "entrada": _txt("Valor da entrada em reais, ex.: '1000'; null se não houver."),
        }
    ),
)


FERRAMENTAS: list[Ferramenta] = [
    Ferramenta(_DEF_REGISTRAR_COMPRA, _registrar_compra),
]
