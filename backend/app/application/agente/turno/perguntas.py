"""Perguntas paralelas do cliente e FAQ da loja (#107).

`antes` roda antes do LLM: extrai as perguntas do que o cliente escreveu no turno (por regras, em
`domain/intencoes.py`), grava em `estado.perguntas_abertas` (a lista vale para a rodada: cada turno
a reescreve) e entrega ao modelo uma nota com o que responder TAMBEM, na mesma mensagem: a
resposta pronta do FAQ (com os dados da loja) ou a ferramenta a chamar (brinde, desconto, e
`consultar_preco` para juros, debito e pagamento dividido: o valor sai do codigo). Pergunta
`outra` com "Outras informacoes" cadastradas manda consultar esse texto da loja.

`depois` roda sobre o texto final: pergunta de FAQ que o modelo nao cobriu ganha a linha do FAQ,
dita pelo codigo, antes da pergunta final da mensagem (a IA continua fazendo uma pergunta so).
Pergunta que tem ferramenta (brinde, desconto, preco, troca) nao ganha linha: quem decide e a
ferramenta. Campo da loja vazio: nada e acrescentado e a nota manda dizer que o vendedor confirma.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada, SaidaProcessada
from app.application.config.modelos import PerfilLoja
from app.domain.intencoes import (
    FAQ,
    Pergunta,
    TipoPergunta,
    extrair_perguntas,
    responder_faq,
    resposta_cobre,
)

_ROTULO = {
    TipoPergunta.HORARIO_DIA: "horário",
    TipoPergunta.ENDERECO: "endereço",
    TipoPergunta.GARANTIA: "garantia",
    TipoPergunta.ENTREGA: "entrega",
    TipoPergunta.NOTA_FISCAL: "nota fiscal",
    TipoPergunta.MOEDA: "moeda",
}
_INSTRUCAO_FERRAMENTA = {
    TipoPergunta.BRINDE: (
        "brinde → chame `liberar_desconto('brinde_ou_beneficio')` e avise que um vendedor vai ver"
    ),
    TipoPergunta.DESCONTO: "desconto → chame `liberar_desconto('mais_desconto')`",
    TipoPergunta.PRECO: (
        "preço → só com a ficha completa (`calcular_proposta`); senão diga o que falta"
    ),
    TipoPergunta.TROCA: "troca → registre o aparelho com `registrar_usado` e siga a qualificação",
    TipoPergunta.VALOR_TROCA: (
        "valor da troca → diga uma vez o `estimativa_troca.maximo_sem_avarias` de "
        "`registrar_usado` (chame com o que já sabe do usado) como o máximo sem avarias "
        '("sem nenhuma avaria ele vale até R$ X; o valor fecha depois das perguntas"), sem o '
        "preço com troca, e volte à pergunta pendente da avaliação; sem modelo e capacidade do "
        "usado, pergunte-os; com a avaliação já fechada, repita o `valor` que a ferramenta "
        "devolver (ele pediu)"
    ),
    TipoPergunta.FOTO: (
        "foto → chame `enviar_foto` com o SKU da cor que ele pediu (vale antes de escolher o "
        "aparelho); com `enviada` falso, diga que não tem foto dessa cor e siga, sem mandar "
        "outra"
    ),
    TipoPergunta.JUROS: (
        "juros → chame `consultar_preco` (com as `parcelas` que ele disse) e diga só o que "
        '`cartao` devolver: use a `cartao.frase_sem_juros` ("sem juros em até Nx de R$ X; acima '
        'disso tem a taxa do cartão", N = `cartao.sem_juros_ate`), nunca "sem juros em até 1x"; '
        "sem aparelho definido, pergunte qual é"
    ),
    TipoPergunta.DEBITO: (
        "débito → chame `consultar_preco` com `forma='debito'` e diga só o `debito.valor`; "
        "sem `debito` na resposta, o vendedor confirma; sem aparelho definido, pergunte qual é"
    ),
    TipoPergunta.PAGAMENTO_MISTO: (
        "pagamento dividido → chame `consultar_preco` com `forma='misto'` e `entrada_pct` "
        "(ex.: metade = 50) ou `entrada` em reais; diga só o que `misto` devolver; com "
        "`misto_recusado`, explique que a loja não divide o pagamento e ofereça Pix ou cartão"
    ),
}
_OUTRAS_INFORMACOES = (
    'outra pergunta → veja "Outras informações" da loja no bloco de dados; se a resposta não '
    "estiver lá, diga que o vendedor confirma, sem inventar (preço, desconto e prazo dali não "
    "valem)"
)
_SEM_DADO = "diga que o vendedor confirma esse dado, sem inventar"


def _para_dict(p: Pergunta) -> dict[str, Any]:
    return {"tipo": p.tipo.value, "dia": p.dia, "trecho": p.trecho}


def _de_dict(d: dict[str, Any]) -> Pergunta | None:
    try:
        return Pergunta(TipoPergunta(d["tipo"]), d.get("dia"), d.get("trecho") or "")
    except (KeyError, ValueError):
        return None


@dataclass(frozen=True, slots=True)
class _PerfilDoTurno:
    """O que o FAQ le: o perfil da loja mais as moedas do pagamento (que vivem noutra tabela)."""

    perfil: PerfilLoja
    moedas: Collection[str]

    @property
    def endereco(self) -> str:
        return self.perfil.endereco

    @property
    def horarios(self) -> Mapping[str, str]:
        return self.perfil.horarios

    @property
    def garantia(self) -> str | None:
        return self.perfil.garantia

    @property
    def entrega_motoboy(self) -> bool:
        return self.perfil.entrega_motoboy

    @property
    def entrega_observacao(self) -> str | None:
        return self.perfil.entrega_observacao

    @property
    def nota_fiscal(self) -> bool | None:
        return self.perfil.nota_fiscal

    @property
    def nota_fiscal_observacao(self) -> str | None:
        return self.perfil.nota_fiscal_observacao

    @property
    def garantia_novo(self) -> str | None:
        return self.perfil.garantia_novo

    @property
    def garantia_seminovo(self) -> str | None:
        return self.perfil.garantia_seminovo


def _faq(ctx: ContextoTurno) -> _PerfilDoTurno:
    return _PerfilDoTurno(ctx.perfil, tuple(m.value for m in ctx.moedas))


def _responder(p: Pergunta, ctx: ContextoTurno, estado: EstadoAtendimento) -> str | None:
    return responder_faq(p, _faq(ctx), hoje=ctx.hoje, condicao=estado.ficha.interesse.condicao)


def _item_da_nota(p: Pergunta, ctx: ContextoTurno, estado: EstadoAtendimento) -> str | None:
    if p.tipo in FAQ:
        rotulo = p.dia if p.dia is not None else _ROTULO[p.tipo]
        resposta = _responder(p, ctx, estado)
        return f"{rotulo} → {resposta if resposta is not None else _SEM_DADO}"
    if p.tipo is TipoPergunta.OUTRA and (ctx.perfil.outras_informacoes or "").strip():
        return _OUTRAS_INFORMACOES
    return _INSTRUCAO_FERRAMENTA.get(p.tipo)


async def antes(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    achadas = extrair_perguntas("\n".join(ctx.textos))
    abertas = tuple(_para_dict(p) for p in achadas)
    if abertas != estado.perguntas_abertas:
        estado = replace(estado, perguntas_abertas=abertas)
    itens = [item for p in achadas if (item := _item_da_nota(p, ctx, estado)) is not None]
    if not itens:
        return ResultadoEntrada(estado=estado)
    nota = (
        "O cliente também perguntou: responda TAMBÉM, na mesma mensagem, e siga com uma "
        "pergunta só sua. " + "; ".join(itens) + "."
    )
    return ResultadoEntrada(estado=estado, notas=(nota,))


_RE_FIM_DE_FRASE = re.compile(r"[.!?]\s+|\n+")


def _antes_da_pergunta_final(texto: str, linha: str) -> str:
    """Poe `linha` antes da ultima frase se ela for pergunta (a pergunta segue por ultimo)."""
    corpo = texto.rstrip()
    if not corpo.endswith("?"):
        return f"{corpo} {linha}"
    corte = None
    for corte in _RE_FIM_DE_FRASE.finditer(corpo[:-1]):  # noqa: B007 - queremos a ultima
        pass
    if corte is None:
        return f"{linha} {corpo}"
    fim_da_cabeca = corte.start() + (0 if "\n" in corte.group() else 1)
    sep = "\n" if "\n" in corte.group() else " "
    return f"{corpo[:fim_da_cabeca]}{sep}{linha}{sep}{corpo[corte.end() :]}"


async def depois(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    linhas: list[str] = []
    tipos: list[str] = []
    for d in estado.perguntas_abertas:
        p = _de_dict(d)
        if p is None or p.tipo not in FAQ:
            continue
        resposta = _responder(p, ctx, estado)
        if resposta is None or resposta in linhas:
            continue
        if resposta_cobre(
            p,
            _faq(ctx),
            texto,
            hoje=ctx.hoje,
            condicao=estado.ficha.interesse.condicao,
        ):
            continue
        linhas.append(resposta)
        if p.tipo.value not in tipos:
            tipos.append(p.tipo.value)
    if not linhas:
        return SaidaProcessada(texto=texto)
    return SaidaProcessada(
        texto=_antes_da_pergunta_final(texto, " ".join(linhas)),
        eventos=(("faq_acrescentada", {"tipos": tipos}),),
    )
