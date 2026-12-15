"""Taxas da maquininha a partir das formas de pagamento do ERP (spec 038).

O ERP entrega, por forma de pagamento, um nome livre e a lista `(parcela, percentual)`; nao ha
campo de bandeira. Este modulo classifica cada forma pelo nome (credito, debito ou nao-cartao),
descobre a bandeira quando ela esta no nome e monta a `TabelaTaxas` da loja:

- bandeira no nome: vale so para ela; sem bandeira, a forma e generica (todas as bandeiras);
- por (chave, bandeira): a maior taxa das formas especificas; sem especifica, a maior das
  genericas; sem nenhuma, a maior entre as bandeiras que vieram para a chave. Assim as 5
  bandeiras ficam sempre preenchidas (a Mastercard e a referencia do "igual");
- debito usa a taxa da parcela 1; credito, as parcelas 1..21.

Dominio puro: sem IO.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from app.domain.pagamento import DEBITO, PARCELAS_MAX, PARCELAS_MIN, ChaveTaxa, TabelaTaxas
from app.domain.valores import Bandeira

_PALAVRAS_CREDITO: Final = frozenset({"credito", "cartao"})
_PALAVRA_DEBITO: Final = "debito"


@dataclass(frozen=True, slots=True)
class FormaPagamentoErp:
    """Uma forma de pagamento do ERP, como veio."""

    nome: str
    ativa: bool
    taxas: tuple[tuple[int, Decimal], ...]
    """`(parcela, percentual)` como veio do ERP (percentual = quanto a maquininha desconta)."""


@dataclass(frozen=True, slots=True)
class TaxasDoErp:
    tabela: TabelaTaxas | None
    """None = o ERP nao tem nenhuma taxa de cartao utilizavel."""
    avisos: tuple[str, ...]


def _palavras(nome: str) -> list[str]:
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z0-9]+", sem_acento.lower())


def _bandeiras_do_nome(palavras: Sequence[str]) -> set[Bandeira]:
    """Bandeiras citadas no nome (palavra sozinha ou duas palavras coladas: "american express")."""
    candidatos = list(palavras)
    candidatos += [a + b for a, b in zip(palavras, palavras[1:], strict=False)]
    achadas: set[Bandeira] = set()
    for candidato in candidatos:
        try:
            achadas.add(Bandeira.parse(candidato))
        except ValueError:
            continue
    return achadas


def _taxas_validas(forma: FormaPagamentoErp, avisos: list[str]) -> dict[int, Decimal]:
    """Taxas aproveitaveis da forma (maior por parcela); o que e invalido vira aviso."""
    validas: dict[int, Decimal] = {}
    for parcela, percentual in forma.taxas:
        if not PARCELAS_MIN <= parcela <= PARCELAS_MAX:
            avisos.append(
                f"Forma '{forma.nome}': parcela {parcela} ignorada "
                f"(fora de {PARCELAS_MIN} a {PARCELAS_MAX})"
            )
        elif percentual < 0:
            avisos.append(f"Forma '{forma.nome}': taxa negativa da parcela {parcela} ignorada")
        else:
            validas[parcela] = max(percentual, validas.get(parcela, percentual))
    return validas


def _lista(numeros: Sequence[int]) -> str:
    textos = [str(n) for n in numeros]
    if len(textos) == 1:
        return textos[0]
    return ", ".join(textos[:-1]) + " e " + textos[-1]


def montar_taxas_erp(formas: Sequence[FormaPagamentoErp]) -> TaxasDoErp:
    avisos: list[str] = []
    especificas: dict[tuple[ChaveTaxa, Bandeira], Decimal] = {}
    genericas: dict[ChaveTaxa, Decimal] = {}

    for forma in formas:
        if not forma.ativa:
            continue
        palavras = _palavras(forma.nome)
        if _PALAVRA_DEBITO in palavras:
            debito = True
        elif _PALAVRAS_CREDITO.intersection(palavras) or _bandeiras_do_nome(palavras):
            debito = False
        else:
            continue  # pix, dinheiro, aparelho, boleto...: nao e cartao
        bandeiras = _bandeiras_do_nome(palavras)

        if not forma.taxas:
            avisos.append(f"Forma '{forma.nome}' ignorada: sem taxas")
            continue
        validas = _taxas_validas(forma, avisos)
        if debito:
            validas = {chave: v for chave, v in validas.items() if chave == 1}
            if not validas:
                avisos.append(f"Forma '{forma.nome}' ignorada: sem taxa da parcela 1")
                continue
            por_chave: dict[ChaveTaxa, Decimal] = {DEBITO: validas[1]}
        else:
            por_chave = {parcela: valor for parcela, valor in validas.items()}

        for chave, valor in por_chave.items():
            if bandeiras:
                for bandeira in bandeiras:
                    atual = especificas.get((chave, bandeira))
                    especificas[(chave, bandeira)] = valor if atual is None else max(atual, valor)
            else:
                atual_generica = genericas.get(chave)
                genericas[chave] = valor if atual_generica is None else max(atual_generica, valor)

    chaves: set[ChaveTaxa] = set(genericas) | {chave for chave, _ in especificas}
    if not chaves:
        return TaxasDoErp(tabela=None, avisos=tuple(avisos))

    taxas: dict[tuple[ChaveTaxa, Bandeira], Decimal | None] = {}
    for chave in chaves:
        das_que_vieram = [v for (c, _), v in especificas.items() if c == chave]
        for bandeira in Bandeira:
            proprio = especificas.get((chave, bandeira))
            if proprio is None:
                proprio = genericas.get(chave)
            taxas[(chave, bandeira)] = proprio if proprio is not None else max(das_que_vieram)

    if DEBITO not in chaves:
        avisos.append("O ERP não tem taxa de débito")
    parcelas = sorted(c for c in chaves if isinstance(c, int))
    if not parcelas:
        avisos.append("O ERP não tem taxa de crédito")
    else:
        faltando = [p for p in range(PARCELAS_MIN, parcelas[-1] + 1) if p not in parcelas]
        if faltando:
            avisos.append(f"O ERP não tem taxa de crédito para as parcelas {_lista(faltando)}")
    return TaxasDoErp(tabela=TabelaTaxas(taxas), avisos=tuple(avisos))
