"""Quando o preco do aparelho pode sair e qual sai (spec 023). Dominio puro.

`decidir_preco` e a regra: o preco trava em modelo + capacidade + data da compra (trava total,
sem liberar no 2o pedido); condicao nao dita -> os dois precos (novo primeiro); a cor so segura o
preco quando as cores tem precos diferentes (pede uma vez, insiste uma vez, depois sai a mais
cara); com o mesmo preco o valor sai e a cor vira a pergunta da mensagem (spec 029).
O valor da troca e a proposta completa continuam exigindo a ficha completa
(`ficha.pode_passar_preco`).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal

from app.domain.catalogo import chave_cor
from app.domain.cores import lista_de_cores
from app.domain.estoque import Condicao, ItemEstoque
from app.domain.intencoes import TipoPergunta, extrair_perguntas
from app.domain.valores import Capacidade

# Trechos que falam do valor da TROCA (o aparelho do cliente), nao do preco do aparelho novo.
_VALOR_DA_TROCA: Final = re.compile(
    r"\bquanto\s+vale\s+(?:o\s+|a\s+)?(?:meu|minha)\b"
    r"|\bvalor\s+(?:d[aeo]s?|na)\s+(?:minha\s+|meu\s+)?troca\b"
    r"|\bvalor\s+d[aeo]s?\s+(?:meu|minha|seu|sua)\s+\w+"
    r"|\bvalor\s+do\s+usado\b"
)
_PEDIDO: Final = re.compile(
    r"\bquanto\b(?!\s+tempo)"  # "quanto custa", "ta quanto", "quanto sai/fica"
    r"|\b(?:qnt|qto|qnto|qts)\b"
    r"|\bvalor(?:es)?\b"
    r"|\bpreco\w*"
    r"|\bcust(?:a|am|ando|aria|ar)\b"
    r"|\bsai\s+por\b"
)


# Pergunta direta sobre o que vale o aparelho do cliente (spec 028): "quanto vale o meu iPhone?",
# "quanto vale a troca?", "quanto voces dao no meu 12?". Mais larga que `_VALOR_DA_TROCA`, que so
# serve para a fala nao contar como pedido de preco do aparelho novo.
_PERGUNTA_VALOR_TROCA: Final = re.compile(
    r"\bquanto\s+(?:o\s+|a\s+)?(?:vale|valem|valeria)\s+(?:o\s+|a\s+)?"
    r"(?:meu|minha|seu|sua|usado|aparelho|troca|celular)\b"
    r"|\bquanto\s+(?:(?:voces?|vcs?|vc|a\s+loja|eles?)\s+)?"
    r"(?:da|dao|daria|dariam|paga|pagam|pagaria|pagariam|oferece|oferecem)\b"
    r".*\b(?:meu|minha|usado|troca)\b"
    r"|\bvalor\s+(?:d[aeo]s?|na)\s+(?:minha\s+|meu\s+)?troca\b"
    r"|\bvalor\s+d[aeo]s?\s+(?:meu|minha|seu|sua)\s+\w+"
    r"|\bvalor\s+do\s+usado\b"
)


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFD", texto)
    sem_acento = "".join(c for c in sem_acento if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", sem_acento.lower()).strip()


def pede_preco(texto: str) -> bool:
    """O cliente pediu preco? ("quanto", "qnt", "valor", "preco", "custa", "ta quanto", "sai por").

    Pergunta sobre o valor da troca ("quanto vale meu iPhone?"), prazo ("quanto tempo?") e
    parcelas ("em quantas vezes?") nao contam.
    """
    limpo = _normalizar(texto)
    if not limpo:
        return False
    sem_troca = _VALOR_DA_TROCA.sub(" ", limpo)
    return _PEDIDO.search(sem_troca) is not None


def pergunta_valor_troca(texto: str) -> bool:
    """O cliente perguntou quanto vale o aparelho dele na troca? ("quanto vale o meu iPhone 12?").

    Com a opcao da loja desmarcada (spec 028) a IA nao diz o valor do usado por conta propria; esta
    pergunta direta e a unica coisa que o libera.
    """
    limpo = _normalizar(texto)
    if not limpo:
        return False
    return _PERGUNTA_VALOR_TROCA.search(limpo) is not None or any(
        p.tipo is TipoPergunta.VALOR_TROCA for p in extrair_perguntas(texto)
    )


# --- decisao do preco (spec 023) ------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FaltaDado:
    """Nenhum valor sai: falta a capacidade ou a data da compra."""

    dado: Literal["capacidade", "data"]


@dataclass(frozen=True, slots=True)
class DoisPrecos:
    """Condicao nao dita e as duas existem; o novo vem primeiro."""

    novo: ItemEstoque
    """Item de referencia: a cor mais cara do novo."""
    seminovo: ItemEstoque
    """Idem do seminovo."""


@dataclass(frozen=True, slots=True)
class PedirCor:
    """Cores com precos diferentes e cor nao escolhida."""

    cores: tuple[str, ...]
    """Todas, sem repetir, as com mais unidades primeiro."""
    insistencia: bool
    """True quando a cor ja foi pedida antes (texto de insistencia)."""


@dataclass(frozen=True, slots=True)
class PrecoExato:
    item: ItemEstoque
    """O item cujo `preco_pix` vale (cor escolhida, unica, mesmo preco ou a mais cara)."""
    cor_assumida: bool
    """True quando o cliente nao escolheu a cor e saiu a mais cara."""
    perguntar_cor: tuple[str, ...] = ()
    """Cores (rotulos prontos) a perguntar nesta mensagem: preco igual entre as cores e nenhuma
    escolhida nem "tanto faz" (spec 029). Vazio = nao pergunta (cor escolhida, assumida, unica)."""


DecisaoPreco = FaltaDado | DoisPrecos | PedirCor | PrecoExato


def _chave(item: ItemEstoque) -> str:
    return chave_cor(item.cor, item.modelo) or (item.cor or "").strip().lower()


def _mais_caro(itens: Sequence[ItemEstoque]) -> ItemEstoque:
    """O de maior preco (empate: o de mais unidades, depois o primeiro da lista)."""
    return max(itens, key=lambda i: (i.preco_pix.valor, i.quantidade))


def decidir_preco(
    itens: Sequence[ItemEstoque],
    *,
    capacidade: Capacidade | None,
    condicao: Condicao | None,
    cor: str | None,
    data_respondida: bool,
    cor_sem_preferencia: bool,
    vezes_cor_pedida: int,
) -> DecisaoPreco:
    """Decide o que sai para o cliente: falta dado, dois precos, pedir a cor ou o preco exato.

    `itens` sao os do modelo (em estoque, ja filtrados por orcamento), nao vazio. Ordem:
    capacidade (se ha mais de uma e nao foi dita) -> data -> condicao -> cor. Na cor: precos
    iguais entre as cores do aparelho+condicao (ou uma cor so) saem direto; precos diferentes sem
    cor escolhida pedem a cor uma vez, insistem uma vez e depois saem pela mais cara. Precos iguais
    com duas ou mais cores, sem cor escolhida nem "tanto faz": o valor sai e `perguntar_cor` leva
    as cores (spec 029).
    """
    if not itens:
        raise ValueError("decidir_preco exige ao menos um item")
    candidatos = list(itens)

    if capacidade is None:
        if len({i.capacidade for i in candidatos}) > 1:
            return FaltaDado("capacidade")
    else:
        candidatos = [i for i in candidatos if i.capacidade == capacidade] or candidatos

    if not data_respondida:
        return FaltaDado("data")

    if condicao is None:
        novos = [i for i in candidatos if i.condicao is Condicao.NOVO]
        seminovos = [i for i in candidatos if i.condicao is Condicao.SEMINOVO]
        if novos and seminovos:
            return DoisPrecos(novo=_mais_caro(novos), seminovo=_mais_caro(seminovos))
    else:
        candidatos = [i for i in candidatos if i.condicao is condicao] or candidatos

    if cor:
        alvo = chave_cor(cor) or cor.strip().lower()
        daquela_cor = [i for i in candidatos if _chave(i) == alvo]
        if daquela_cor:
            return PrecoExato(_mais_caro(daquela_cor), cor_assumida=False)

    precos_por_cor: dict[str, ItemEstoque] = {}
    for i in candidatos:
        if not i.cor or not i.cor.strip():
            continue  # cor nao informada pelo ERP nao conta como cor diferente
        chave = _chave(i)
        atual = precos_por_cor.get(chave)
        if atual is None or i.preco_pix.valor > atual.preco_pix.valor:
            precos_por_cor[chave] = i
    precos = {i.preco_pix.valor for i in precos_por_cor.values()}
    mais_caro = _mais_caro(candidatos)
    if len(precos_por_cor) < 2:
        return PrecoExato(mais_caro, cor_assumida=False)
    if len(precos) < 2:
        # mesmo preco entre as cores: o valor sai e a pergunta da mensagem passa a ser a cor
        perguntar = () if cor or cor_sem_preferencia else lista_de_cores(candidatos)
        return PrecoExato(mais_caro, cor_assumida=False, perguntar_cor=perguntar)

    if vezes_cor_pedida == 0:
        return PedirCor(lista_de_cores(candidatos), insistencia=False)
    if vezes_cor_pedida == 1 and not cor_sem_preferencia:
        return PedirCor(lista_de_cores(candidatos), insistencia=True)
    return PrecoExato(mais_caro, cor_assumida=True)
