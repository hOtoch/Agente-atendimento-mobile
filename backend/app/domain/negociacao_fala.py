"""Falas de negociacao do cliente (spec 024): ameaca de ir embora e citacao de concorrente.

Puro, sem IO. O CODIGO le a fala e decide se o gancho do turno age; a IA so conversa.
Comparacao sem acento e sem diferenca de caixa.

Spec 028: `pede_desconto` (reexportada de `desinteresse`), `valor_citado` (o preco na fala) e
`faz_contraproposta` ("se fizer 3.300 eu fecho": o cliente propoe o valor dele).
"""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal
from typing import Final

from app.domain.desinteresse import pede_desconto as pede_desconto  # reexporta (spec 028)

_NEGADORES: Final = frozenset({"nao", "nem", "nunca", "jamais"})
_JANELA_DA_NEGACAO: Final = 3
_FIM_DE_FRASE: Final = re.compile(r"[,.;!?]")

_OUTRO_LUGAR: Final = r"(?:outr[oa]s?|concorrenc\w*|concorrente\w*)"
_AMEACAS_SEMPRE: Final = tuple(
    re.compile(padrao)
    for padrao in (
        rf"\bvou (?:comprar|procurar|fechar|buscar) (?:em|na|no|com|de) {_OUTRO_LUGAR}\b",
        r"\bvou (?:desistir|cancelar)\b",
        r"\bdeixa pra la\b",
    )
)
_VOU_EMBORA: Final = re.compile(r"\bvou embora\b")
_CONTEXTO_DE_COMPRA: Final = re.compile(
    r"\b(?:desconto\w*|caro|cara|salgad[oa]|preco|valor|parcela\w*|baixa\w*|abaixa\w*|"
    r"melhor|compra\w*|senao|proposta|oferta|condicao|barato)\b|\bse nao\b"
)

_CITA_CONCORRENTE: Final = tuple(
    re.compile(padrao)
    for padrao in (
        r"\boutr[ao]s? (?:loja|lojas|revenda|revendas|lugar|lugares)\b",
        r"\bconcorrent\w*|\bconcorrenc\w*",
        r"\b(?:no|num|nesse|naquele) (?:outro )?site\b",
        r"\bmercado livre\b|\bmagalu\b|\bmagazine\b|\bamazon\b|\bshopee\b|\bamericanas\b",
        r"\bfast ?shop\b|\bcasas bahia\b|\bkabum\b|\bponto frio\b",
        r"\bmais barato (?:no|na|em|la)\b",
        r"\bla (?:na|no) (?!minha|meu|casa|roca|escola|faculdade|trabalho|firma|empresa)\w+",
    )
)


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", sem_acento).strip()


def _negada(texto: str, inicio: int) -> bool:
    """Negador ate 3 palavras antes de `inicio`, dentro da mesma oracao."""
    oracao = _FIM_DE_FRASE.split(texto[:inicio])[-1]
    return any(p in _NEGADORES for p in oracao.split()[-_JANELA_DA_NEGACAO:])


def ameaca_ir_embora(texto: str) -> bool:
    """O cliente ameaca ir comprar em outro lugar se nao baixar o preco.

    "vou embora" so conta com contexto de compra/preco/desconto na fala ("vou embora as 18h"
    e so um aviso). Negado ("nao vou comprar em outro lugar") nao conta.
    """
    t = _normalizar(texto)
    for padrao in _AMEACAS_SEMPRE:
        achou = padrao.search(t)
        if achou and not _negada(t, achou.start()):
            return True
    achou = _VOU_EMBORA.search(t)
    return bool(achou and not _negada(t, achou.start()) and _CONTEXTO_DE_COMPRA.search(t))


def cita_concorrente(texto: str) -> bool:
    """O cliente cita outra loja, o concorrente ou um site (com ou sem valor)."""
    t = _normalizar(texto)
    return any(padrao.search(t) for padrao in _CITA_CONCORRENTE)


_VALOR_MIL: Final = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*mil\b")
_VALOR_RS: Final = re.compile(r"r\$\s*(\d[\d.,]*)")
_VALOR_COM_PONTO: Final = re.compile(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?)(?![\d.])")
_VALOR_SIMPLES: Final = re.compile(
    r"(?<![\d.,])(\d{3,6}(?:[.,]\d{1,2})?)(?![\d.,]|\s*(?:gb|tb|g\b|x\b|%|mah))"
)
_VALOR_MINIMO: Final = Decimal(300)
"""Abaixo disso nao e preco de aparelho (capacidade, numero de parcelas, modelo)."""
_COM_PONTO_DE_MILHAR: Final = re.compile(r"^\d{1,3}(?:\.\d{3})+$")

_VERBO_DE_CONTRAPROPOSTA: Final = re.compile(
    r"\b(?:faz|fazem|fazer|fizer|fizerem|faca|fecha|fechar|fecho|fechamos|chega|chegar|chegando|"
    r"consegue|deixa|deixar|deixando|pago|pagar|pagaria|paga|topa|topam|levo|levar)\b"
)


def _parse_valor(bruto: str) -> Decimal | None:
    s = bruto.strip(".,")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif _COM_PONTO_DE_MILHAR.match(s):
        s = s.replace(".", "")
    try:
        return Decimal(s)
    except ArithmeticError:
        return None


def valor_citado(texto: str) -> Decimal | None:
    """O primeiro preco que o cliente escreveu ('R$ 4.999', '4.500', '3800,50', '4 mil'), ou None.

    So conta de R$ 300 para cima e ignora capacidade ('256 GB'), parcelas ('12x') e modelo ('15').
    O valor e do CODIGO ler: a IA nao extrai numero de cabeca (CLAUDE.md 1.1)."""
    t = _normalizar(texto)
    if achou := _VALOR_MIL.search(t):
        base = _parse_valor(achou.group(1).replace(",", "."))
        valor = base * 1000 if base is not None else None
        if valor is not None and valor >= _VALOR_MINIMO:
            return valor
    for padrao in (_VALOR_RS, _VALOR_COM_PONTO, _VALOR_SIMPLES):
        for achou in padrao.finditer(t):
            if padrao is _VALOR_SIMPLES and _e_capacidade(t, achou):
                continue  # "o de 512", "o 512": a versao do aparelho, nao um preco
            valor = _parse_valor(achou.group(1))
            if valor is not None and valor >= _VALOR_MINIMO:
                return valor
    return None


def _e_capacidade(t: str, achou: re.Match[str]) -> bool:
    return achou.group(1) in _CAPACIDADES or bool(_CAPACIDADE_ANTES.search(t[: achou.start()]))


def _valores_na_fala(texto: str) -> list[Decimal]:
    """Cada preco escrito na fala, na ordem e pela posicao (um trecho conta uma vez so, mesmo
    lido por dois padroes, como 'R$ 3.300'); mesmos filtros de `valor_citado`, 'N mil' incluido."""
    t = _normalizar(texto)
    achados: list[tuple[int, int, Decimal]] = []
    for padrao in (_VALOR_MIL, _VALOR_RS, _VALOR_COM_PONTO, _VALOR_SIMPLES):
        for achou in padrao.finditer(t):
            if any(achou.start() < fim and inicio < achou.end() for inicio, fim, _ in achados):
                continue
            if padrao is _VALOR_SIMPLES and _e_capacidade(t, achou):
                continue
            if padrao is _VALOR_MIL:
                base = _parse_valor(achou.group(1).replace(",", "."))
                valor = base * 1000 if base is not None else None
            else:
                valor = _parse_valor(achou.group(1))
            if valor is not None and valor >= _VALOR_MINIMO:
                achados.append((achou.start(), achou.end(), valor))
    return [valor for _, _, valor in sorted(achados)]


def _pagamento_dividido(texto: str) -> bool:
    """Dois precos diferentes, ou o mesmo preco em duas formas de pagamento ('1500 no pix e 1500
    no cartao'): e a divisao do pagamento, nao o preco proposto. A proposta repetida ('faz 3300?
    3300 no pix eu fecho') continua sendo uma so."""
    valores = _valores_na_fala(texto)
    if len(set(valores)) > 1:
        return True
    formas = set(_FORMAS.findall(_normalizar(texto)))
    return len(valores) > 1 and len(formas) > 1


_CAPACIDADE_ANTES: Final = re.compile(r"\b(?:o|a|do|da|no|na) de\s*$")
_CAPACIDADES: Final = frozenset({"512", "1024", "2048"})
"""Capacidades (em GB) que passam do minimo de preco: sem 'R$', ponto ou 'mil' nao sao preco."""
_FORMAS: Final = re.compile(
    r"\b(pix|cartao|credito|debito|dinheiro|especie|boleto|agora|depois|semana)\b"
)
_FORMA_DE_PAGAMENTO: Final = re.compile(
    r"\bentrada\b|\bo rest(?:o|ante)\b|\bparcel|\bvezes\b|\d\s*x\b|\bpor mes\b"
)
"""Entrada, parcela e pagamento dividido: o numero e parte do pagamento, nao o preco proposto."""


def faz_contraproposta(texto: str) -> bool:
    """O cliente propoe o valor dele ('faz 3.300 no Pix?', 'se fizer 3.300 eu fecho hoje',
    'consegue chegar em 3300?'): um valor na fala e um verbo de proposta. Sem o verbo ('3.470 ta
    puxado', 'o preco e 3.470?') e so comentario sobre o nosso preco."""
    t = _normalizar(texto)
    if _FORMA_DE_PAGAMENTO.search(t) or _pagamento_dividido(texto):
        return False  # entrada, parcela, "o resto", ou o pagamento dividido em dois valores
    return valor_citado(texto) is not None and _VERBO_DE_CONTRAPROPOSTA.search(t) is not None
