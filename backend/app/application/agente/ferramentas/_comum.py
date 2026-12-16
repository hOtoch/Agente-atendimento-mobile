"""Pecas compartilhadas das ferramentas: leitura defensiva da entrada, situacao da ficha,
esquemas e invalidacao de acordo/confirmacao velhos."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from typing import Any

from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.pergunta_pagamento import (
    pergunta_pagamento_ao_cliente,
)
from app.application.config.modelos import LojaNaoEncontrada
from app.application.llm import DefinicaoFerramenta
from app.domain.estoque import (
    Condicao,
    ModeloAmbiguo,
    ModeloResolvido,
    resolver_modelo,
)
from app.domain.ficha import Ficha, Pendencia, TipoPagamento, pendencias
from app.domain.nome_cliente import nome_a_pedir, valores_liberados
from app.domain.valores import Capacidade, ModeloAparelho

_P = Pendencia
_TEXTOS_PENDENCIA: dict[Pendencia, tuple[str, str]] = {
    _P.APARELHO_MODELO: ("modelo do aparelho desejado", "Qual aparelho você está procurando?"),
    _P.APARELHO_CAPACIDADE: (
        "capacidade do aparelho desejado",
        "Qual capacidade de armazenamento você prefere?",
    ),
    _P.ESTOQUE_CONFIRMADO: (
        "item do estoque confirmado",
        "Qual das opções disponíveis no estoque você prefere?",
    ),
    _P.TEM_TROCA: ("se tem aparelho para dar na troca", "Você vai dar um aparelho usado na troca?"),
    _P.USADO_MODELO: ("modelo do aparelho usado", "Qual é o modelo do seu aparelho usado?"),
    _P.USADO_CAPACIDADE: (
        "capacidade do aparelho usado",
        "Qual a capacidade de armazenamento dele?",
    ),
    _P.USADO_TELA: ("estado da tela do usado", "A tela dele está trincada ou com algum dano?"),
    _P.USADO_TRASEIRA: (
        "estado do vidro traseiro do usado",
        "O vidro traseiro está trincado ou danificado?",
    ),
    _P.USADO_CARCACA: ("estado da carcaça do usado", "A carcaça tem marcas ou amassados?"),
    _P.USADO_BATERIA: (
        "saúde da bateria do usado",
        "Qual a saúde da bateria dele (em Ajustes, Bateria)?",
    ),
    _P.DATA_COMPRA: ("data prevista da compra", "Quando você pretende fazer a compra?"),
    _P.PAGAMENTO_TIPO: (
        "forma de pagamento",
        "Como você prefere pagar: Pix, débito, cartão de crédito ou entrada mais cartão?",
    ),
    _P.PAGAMENTO_PARCELAS: ("número de parcelas", "Em quantas vezes você quer parcelar?"),
    _P.PAGAMENTO_ENTRADA: ("valor da entrada", "Quanto você quer dar de entrada?"),
}


@dataclass(frozen=True, slots=True)
class ResultadoFerramenta:
    conteudo: dict[str, Any]
    """JSON curto que volta para o LLM."""
    estado: EstadoAtendimento
    eventos: list[dict[str, Any]] = field(default_factory=list)
    erro: bool = False


@dataclass(frozen=True, slots=True)
class _Saida:
    conteudo: dict[str, Any]
    estado: EstadoAtendimento


type _Handler = Callable[
    [dict[str, Any], EstadoAtendimento, ContextoFerramentas], Awaitable[_Saida]
]


@dataclass(frozen=True, slots=True)
class Ferramenta:
    """Uma ferramenta do agente: a definicao que vai ao LLM e o handler que a executa."""

    definicao: DefinicaoFerramenta
    handler: _Handler


# --- leitura da entrada (o LLM pode errar tipos mesmo com esquema strict) -------------------


def _texto_obrigatorio(entrada: dict[str, Any], campo: str) -> str:
    valor = entrada.get(campo)
    if not isinstance(valor, str) or not valor.strip():
        raise ErroFerramenta(f"O campo '{campo}' é obrigatório e deve ser um texto.")
    return valor.strip()


def _texto_opcional(entrada: dict[str, Any], campo: str) -> str | None:
    valor = entrada.get(campo)
    if valor is None:
        return None
    if not isinstance(valor, str):
        raise ErroFerramenta(f"O campo '{campo}' deve ser um texto ou null.")
    return valor.strip() or None


def _condicao_opcional(entrada: dict[str, Any]) -> Condicao | None:
    texto = _texto_opcional(entrada, "condicao")
    if texto is None:
        return None
    try:
        return Condicao(texto.lower())
    except ValueError:
        raise ErroFerramenta(
            f"Condição inválida: {texto!r}. Use 'novo', 'seminovo' ou null."
        ) from None


def _bool_opcional(entrada: dict[str, Any], campo: str) -> bool | None:
    valor = entrada.get(campo)
    if valor is None or isinstance(valor, bool):
        return valor
    raise ErroFerramenta(f"O campo '{campo}' deve ser verdadeiro, falso ou null.")


def _int_opcional(entrada: dict[str, Any], campo: str) -> int | None:
    valor = entrada.get(campo)
    if valor is None:
        return None
    if isinstance(valor, bool):
        raise ErroFerramenta(f"O campo '{campo}' deve ser um número inteiro.")
    if isinstance(valor, int):
        return valor
    if isinstance(valor, str) and valor.strip().isdigit():
        return int(valor.strip())
    raise ErroFerramenta(f"O campo '{campo}' deve ser um número inteiro.")


def _capacidade_opcional(entrada: dict[str, Any], campo: str = "capacidade") -> Capacidade | None:
    valor = entrada.get(campo)
    if valor is None:
        return None
    if isinstance(valor, bool) or not isinstance(valor, str | int):
        raise ErroFerramenta(f"O campo '{campo}' deve ser um texto como '128GB'.")
    try:
        return Capacidade(valor)
    except ValueError:
        raise ErroFerramenta(
            f"Capacidade inválida: {valor!r}. Use algo como '128GB', '256GB' ou '1TB'."
        ) from None


_MAX_MODELOS_LISTADOS = 40


def _nome_exibicao(modelo: ModeloAparelho) -> str:
    """'iPhone 15' para Apple; 'Samsung Galaxy S23' para as demais marcas."""
    if modelo.marca == "Apple" or modelo.nome.lower().startswith(modelo.marca.lower()):
        return modelo.nome
    return f"{modelo.marca} {modelo.nome}"


async def _modelos_em_estoque(ctx: ContextoFerramentas) -> list[ModeloAparelho]:
    try:
        linhas = await ctx.config.obter_estoque(ctx.loja_id)
    except LojaNaoEncontrada:
        return []
    return list(dict.fromkeys(linha.modelo for linha in linhas if linha.quantidade > 0))


def _lista(modelos: list[ModeloAparelho]) -> list[str]:
    return [_nome_exibicao(m) for m in modelos[:_MAX_MODELOS_LISTADOS]]


async def _modelo_da_loja(texto: str, ctx: ContextoFerramentas) -> ModeloAparelho:
    """iPhone conhecido ou modelo que a loja tem no estoque; senao, erro com as opcoes."""
    em_estoque = await _modelos_em_estoque(ctx)
    resolucao = resolver_modelo(texto, em_estoque)
    if isinstance(resolucao, ModeloResolvido):
        return resolucao.modelo
    if isinstance(resolucao, ModeloAmbiguo):
        candidatos = _lista(list(resolucao.candidatos))
        raise ErroFerramenta(
            f"'{texto}' corresponde a mais de um modelo da loja: {', '.join(candidatos)}. "
            "Pergunte ao cliente qual deles.",
            modelos_no_estoque=candidatos,
        )
    nomes = _lista(em_estoque)
    extra = (
        " Modelos no estoque agora: " + ", ".join(nomes) + "."
        if nomes
        else " Consulte o estoque com consultar_estoque para ver as opções."
    )
    raise ErroFerramenta(
        f"Não encontrei '{texto}' entre os aparelhos da loja.{extra}",
        modelos_no_estoque=nomes,
    )


# --- ficha ----------------------------------------------------------------------------------


def _situacao(ficha: Ficha) -> dict[str, Any]:
    faltas = pendencias(ficha)
    return {
        "faltam": [_TEXTOS_PENDENCIA[p][0] for p in faltas],
        "proxima_pergunta": _TEXTOS_PENDENCIA[faltas[0]][1] if faltas else None,
    }


async def _com_formas_na_pergunta(saida: _Saida, ctx: ContextoFerramentas) -> dict[str, Any]:
    """A `proxima_pergunta` de pagamento lista so as formas que a loja aceita.

    Os handlers montam a pergunta com o texto padrao (todas as formas); aqui, num ponto so, ela e
    trocada pela versao da config da loja (lida a cada chamada).
    """
    conteudo = saida.conteudo
    faltas = pendencias(saida.estado.ficha)
    if "proxima_pergunta" not in conteudo or not faltas or faltas[0] is not _P.PAGAMENTO_TIPO:
        return conteudo
    formas = (await ctx.config.obter_pagamento(ctx.loja_id)).formas
    return {**conteudo, "proxima_pergunta": pergunta_pagamento_ao_cliente(formas)}


def _bloqueio(ficha: Ficha) -> dict[str, Any]:
    faltas = pendencias(ficha)
    return {
        "bloqueado": True,
        "mensagem": (
            "Ainda não posso informar valores: a ficha de qualificação está incompleta. "
            "Pergunte ao cliente o que falta, uma coisa por vez."
        ),
        "pendencias": [_TEXTOS_PENDENCIA[p][0] for p in faltas],
        "proxima_pergunta": _TEXTOS_PENDENCIA[faltas[0]][1],
    }


# --- nome antes de qualquer valor (spec 048) ------------------------------------------------------

PERGUNTA_NOME = "Como posso te chamar?"


def valores_liberados_no_estado(estado: EstadoAtendimento) -> bool:
    """Um valor (preco, proposta, troca, sugestoes com preco, desconto) pode sair neste turno?"""
    return valores_liberados(
        nome_conhecido=bool(estado.nome_cliente),
        nome_pedido_na_mensagem=estado.nome_pedido_na_mensagem,
        mensagens_cliente=estado.mensagens_cliente,
    )


def nome_a_pedir_no_estado(estado: EstadoAtendimento) -> bool:
    """O nome ainda e desconhecido e nunca foi pedido nesta conversa."""
    return nome_a_pedir(
        nome_conhecido=bool(estado.nome_cliente),
        nome_pedido_na_mensagem=estado.nome_pedido_na_mensagem,
    )


def com_nome_pedido(estado: EstadoAtendimento) -> EstadoAtendimento:
    """Grava em que mensagem do cliente o nome foi pedido (so a primeira vez)."""
    if estado.nome_pedido_na_mensagem is not None:
        return estado
    return replace(estado, nome_pedido_na_mensagem=estado.mensagens_cliente)


def trava_do_nome(estado: EstadoAtendimento) -> _Saida | None:
    """A saida de uma ferramenta de valor sem o nome do cliente: nenhum numero em reais, so a
    pergunta do nome. `None` quando o valor pode sair. O estado grava que o nome foi pedido."""
    if valores_liberados_no_estado(estado):
        return None
    return _Saida(
        {
            "status": "bloqueado_nome",
            "proxima_pergunta": PERGUNTA_NOME,
            "mensagem": (
                "Antes de passar valores, pergunte como pode chamar o cliente (uma vez só)."
            ),
        },
        com_nome_pedido(estado),
    )


# --- definicoes (esquemas strict: todas as propriedades em required, opcionais com null) ----
# A API soma no maximo 16 campos com uniao (null/anyOf) entre as ferramentas strict: as que so
# recebem texto (ja validado no handler) ficam sem strict para caber no limite.


def _objeto(propriedades: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": propriedades,
        "required": list(propriedades),
        "additionalProperties": False,
    }


def _txt(descricao: str, nulo: bool = True) -> dict[str, Any]:
    return {"type": ["string", "null"] if nulo else "string", "description": descricao}


def _bool(descricao: str, nulo: bool = True) -> dict[str, Any]:
    return {"type": ["boolean", "null"] if nulo else "boolean", "description": descricao}


_TIPOS_PAGAMENTO = [t.value for t in TipoPagamento]


def _condicao_esquema() -> dict[str, Any]:
    # Enum anulavel vai em anyOf: a API recusa `enum` com `type` em lista.
    return {
        "anyOf": [{"type": "string", "enum": [c.value for c in Condicao]}, {"type": "null"}],
        "description": "Condição que o cliente quer: novo ou seminovo; null se ele não disse.",
    }


def _sem_acordo_velho(antes: EstadoAtendimento, depois: EstadoAtendimento) -> EstadoAtendimento:
    """Mudou a ficha, o desconto ou a proposta depois de fechar? O acordo antigo deixa de valer."""
    if depois.acordo is None or depois.acordo is not antes.acordo:
        return depois
    mudou = (
        depois.ficha != antes.ficha
        or depois.desconto != antes.desconto
        or depois.ultima_proposta != antes.ultima_proposta
        or depois.retirada != antes.retirada
    )
    return replace(depois, acordo=None) if mudou else depois


def _sem_confirmacao_velha(
    antes: EstadoAtendimento, depois: EstadoAtendimento
) -> EstadoAtendimento:
    """O aceite cai quando o pedido muda; a retirada ou entrega combinada cai junto com ele."""
    novo = _sem_aceite_velho(antes, depois)
    if novo.retirada is not None and not novo.pedido_confirmado:
        return replace(novo, retirada=None)
    return novo


def _sem_aceite_velho(antes: EstadoAtendimento, depois: EstadoAtendimento) -> EstadoAtendimento:
    """Mudou a ficha, o desconto ou a proposta sem refazer a ficha de confirmacao? O aceite cai."""
    if (
        depois.confirmacao is not antes.confirmacao
        or depois.pedido_confirmado != antes.pedido_confirmado
    ):
        return depois  # a propria ferramenta mexeu na confirmacao
    if depois.confirmacao is None and not depois.pedido_confirmado:
        return depois
    mudou = (
        depois.ficha != antes.ficha
        or depois.desconto != antes.desconto
        or depois.ultima_proposta != antes.ultima_proposta
    )
    return replace(depois, confirmacao=None, pedido_confirmado=False) if mudou else depois
