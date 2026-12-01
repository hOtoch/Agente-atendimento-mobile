"""Recomendacao consultiva: o principal dentro do orcamento e UM upsell justificado (sem IO).

O codigo decide, o LLM so apresenta:
- `parse_orcamento`: "ate 2.500", "2,5 mil", "R$ 2500" -> `Dinheiro`.
- `recomendar`: o melhor item dentro do teto para o uso e o proximo degrau (mesmo modelo e condicao
  com a proxima capacidade, ou o modelo logo acima na linha), ate `UPSELL_MAX_PCT` acima do
  principal, sempre com estoque, da mesma marca e com o motivo ligado ao uso do cliente.
- `candidato_de_upgrade`: o mesmo degrau depois da ficha, sem passar do orcamento.

O principal e o mais novo dentro do teto (ordem de lancamento de `MODELOS_IPHONE`); marcas sem essa
ordem ficam com o de maior preco dentro do teto. O upsell e a unica excecao ao teto do cliente.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Final, Literal

from app.domain.aparelho import MODELOS_IPHONE
from app.domain.estoque import Condicao, ItemEstoque
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

UPSELL_MAX_PCT: Final = Decimal("0.25")
"""O upsell custa no maximo 25% a mais que o item principal."""

CAPACIDADE_MINIMA_FOTOS: Final = Capacidade(128)
ORCAMENTO_MINIMO: Final = Dinheiro(Decimal(100))
"""Abaixo disso o valor e quase certamente erro de leitura ("2.5" em vez de "2,5 mil")."""


# --- orcamento ---------------------------------------------------------------------------------

_MULTIPLICADOR = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:mil|k)\b")
_NUMERO = re.compile(r"\d[\d.,]*")
_NEGATIVO = re.compile(r"-\s*\d")


def _sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()


def parse_orcamento(texto: str) -> Dinheiro:
    """Valor em reais de um texto livre pt-BR. `ValueError` se nao achar um valor plausivel."""
    bruto = _sem_acento(texto)
    if _NEGATIVO.search(bruto):
        raise ValueError(f"orcamento invalido: {texto!r}")
    try:
        mil = _MULTIPLICADOR.search(bruto)
        if mil is not None:
            valor = Dinheiro(Decimal(mil.group(1).replace(",", ".")) * 1000)
        else:
            numero = _NUMERO.search(bruto)
            if numero is None:
                raise ValueError(f"orcamento sem valor: {texto!r}")
            valor = Dinheiro.de(numero.group().rstrip(".,"))
    except InvalidOperation:
        raise ValueError(f"orcamento invalido: {texto!r}") from None
    if valor < ORCAMENTO_MINIMO:
        raise ValueError(f"orcamento baixo demais para um aparelho: {texto!r}")
    return valor


_SEM_LIMITE = re.compile(
    r"\bsem (?:limite|teto|orcamento)\b|\bnao tem (?:limite|teto)\b|\bqualquer valor\b"
)


def sem_limite(texto: str) -> bool:
    """O cliente disse que nao ha teto ("sem limite", "sem teto"): o orcamento anterior some."""
    return _SEM_LIMITE.search(_sem_acento(texto)) is not None


def formatar_orcamento(valor: Dinheiro) -> str:
    """`R$ 2.500` (inteiro, sem centavos) ou `R$ 2.499,90`: como o cliente fala."""
    return str(valor).removesuffix(",00")


# --- uso ---------------------------------------------------------------------------------------


class Uso(StrEnum):
    FOTOS = "fotos"
    JOGOS = "jogos"
    TRABALHO = "trabalho"
    PRESENTE = "presente"


_PALAVRAS_DO_USO: Final[dict[Uso, tuple[str, ...]]] = {
    Uso.FOTOS: ("foto", "camera", "video", "selfie"),
    Uso.JOGOS: ("jog", "game", "gamer"),
    Uso.TRABALHO: ("trabalh", "servico", "profission"),
    Uso.PRESENTE: ("present",),
}
_PRIORIDADE_DO_MOTIVO: Final = (Uso.FOTOS, Uso.JOGOS, Uso.TRABALHO, Uso.PRESENTE)


def usos_de(texto: str | None) -> frozenset[Uso]:
    """Os usos que o texto livre do cliente cita (vazio: uso geral ou nao informado)."""
    if not texto:
        return frozenset()
    normal = _sem_acento(texto)
    return frozenset(
        uso for uso, palavras in _PALAVRAS_DO_USO.items() if any(p in normal for p in palavras)
    )


def _uso_do_motivo(usos: frozenset[Uso]) -> Uso | None:
    return next((u for u in _PRIORIDADE_DO_MOTIVO if u in usos), None)


# --- resultado ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Upsell:
    """O degrau acima, com o motivo (ligado ao uso) que a IA usa para criar desejo."""

    item: ItemEstoque
    motivo: str
    tipo: Literal["capacidade", "modelo"]


@dataclass(frozen=True, slots=True)
class Recomendacao:
    principal: ItemEstoque
    motivo: str
    upsell: Upsell | None = None
    acima_do_orcamento: bool = False
    """Nada coube no teto: o principal e o mais barato do estoque, acima do que o cliente disse."""


# --- escolha -----------------------------------------------------------------------------------


def _nome(modelo: ModeloAparelho) -> str:
    if modelo.marca == "Apple" or modelo.nome.lower().startswith(modelo.marca.lower()):
        return modelo.nome
    return f"{modelo.marca} {modelo.nome}"


def _posicao_na_linha(modelo: ModeloAparelho) -> int | None:
    """Posicao do iPhone na ordem de lancamento; None para modelo sem ordem conhecida."""
    if modelo.marca != "Apple" or modelo.nome not in MODELOS_IPHONE:
        return None
    return MODELOS_IPHONE.index(modelo.nome)


def _ordem_condicao(condicao: Condicao) -> int:
    return 0 if condicao is Condicao.NOVO else 1


def _chave_principal(item: ItemEstoque) -> tuple[int, int, int, Decimal, int, str]:
    posicao = _posicao_na_linha(item.modelo)
    preco = item.preco_pix.valor
    return (
        0 if posicao is not None else 1,  # com ordem de lancamento antes das sem ordem
        -(posicao or 0),  # mais novo primeiro
        _ordem_condicao(item.condicao),
        preco if posicao is not None else -preco,  # sem ordem: o de maior preco no teto
        int(item.capacidade),
        item.sku,
    )


def _escolher_principal(pool: list[ItemEstoque], usos: frozenset[Uso]) -> ItemEstoque:
    if Uso.PRESENTE in usos:
        pool = [i for i in pool if i.condicao is Condicao.NOVO] or pool
    if Uso.FOTOS in usos:
        pool = [i for i in pool if i.capacidade >= CAPACIDADE_MINIMA_FOTOS] or pool
    return min(pool, key=_chave_principal)


_MOTIVO_PRINCIPAL: Final[dict[Uso | None, str]] = {
    Uso.FOTOS: "é o modelo mais recente dentro do orçamento, com {cap} para guardar as fotos",
    Uso.JOGOS: "é o modelo mais recente dentro do orçamento, o que ajuda no desempenho dos jogos",
    Uso.TRABALHO: "é o modelo mais recente dentro do orçamento, para o dia a dia de trabalho",
    Uso.PRESENTE: "é o mais novo que cabe no orçamento, uma escolha segura para presentear",
    None: "é o modelo mais recente dentro do orçamento",
}
_MOTIVO_ACIMA_DO_ORCAMENTO = (
    "é o mais em conta do estoque, mas fica acima do orçamento que o cliente comentou"
)
_MOTIVO_CAPACIDADE: Final[dict[Uso | None, str]] = {
    Uso.FOTOS: "o {cap} guarda {mais} de fotos e vídeos",
    Uso.JOGOS: "o {cap} tem {mais} de espaço para jogos e atualizações",
    Uso.TRABALHO: "o {cap} dá {mais} de espaço para arquivos e aplicativos de trabalho",
    Uso.PRESENTE: "o {cap} é um presente que não enche tão cedo: {mais} de espaço",
    None: "o {cap} dá {mais} de espaço, sem precisar apagar nada",
}
_MOTIVO_MODELO_GANCHO: Final[dict[Uso | None, str]] = {
    Uso.FOTOS: ", um passo acima para quem faz muitas fotos",
    Uso.JOGOS: ", um passo acima para jogar com mais folga",
    Uso.TRABALHO: ", um passo acima para o dia a dia de trabalho",
    Uso.PRESENTE: ", um presente ainda mais completo",
    None: "",
}


def _motivo_principal(item: ItemEstoque, usos: frozenset[Uso], acima: bool) -> str:
    if acima:
        return _MOTIVO_ACIMA_DO_ORCAMENTO
    return _MOTIVO_PRINCIPAL[_uso_do_motivo(usos)].format(cap=item.capacidade)


def _mais_espaco(de: Capacidade, para: Capacidade) -> str:
    return "o dobro" if para == 2 * de else "muito mais"


def _teto_do_upsell(principal: ItemEstoque) -> Dinheiro:
    return principal.preco_pix * (1 + UPSELL_MAX_PCT)


def _cabe(candidato: ItemEstoque, base: ItemEstoque, orcamento_max: Dinheiro | None) -> bool:
    return (
        base.preco_pix < candidato.preco_pix <= _teto_do_upsell(base)
        and (orcamento_max is None or candidato.preco_pix <= orcamento_max)
        and candidato.modelo.marca == base.modelo.marca
    )


def _degrau_de_capacidade(
    pool: list[ItemEstoque], base: ItemEstoque, orcamento_max: Dinheiro | None
) -> ItemEstoque | None:
    """Proxima capacidade do mesmo modelo e condicao: so o degrau imediato, o mais barato dele."""
    maiores = [
        i
        for i in pool
        if i.modelo == base.modelo
        and i.condicao is base.condicao
        and i.capacidade > base.capacidade
    ]
    if not maiores:
        return None
    proxima = min(i.capacidade for i in maiores)
    candidatos = sorted((i for i in maiores if i.capacidade == proxima), key=_chave_preco)
    return next((i for i in candidatos if _cabe(i, base, orcamento_max)), None)


def _chave_preco(item: ItemEstoque) -> tuple[Decimal, str]:
    return item.preco_pix.valor, item.sku


def _degrau_de_modelo(
    pool: list[ItemEstoque], base: ItemEstoque, orcamento_max: Dinheiro | None
) -> ItemEstoque | None:
    """O modelo logo acima na linha que tem estoque (so ele); da menor capacidade que serve."""
    posicao = _posicao_na_linha(base.modelo)
    if posicao is None:
        return None
    acima = [
        (p, i)
        for i in pool
        if i.modelo.marca == base.modelo.marca
        and (p := _posicao_na_linha(i.modelo)) is not None
        and p > posicao
    ]
    if not acima:
        return None
    proximo = min(p for p, _ in acima)
    candidatos = sorted(
        (i for p, i in acima if p == proximo and i.capacidade >= base.capacidade),
        key=lambda i: (
            0 if i.condicao is base.condicao else 1,
            int(i.capacidade),
            *_chave_preco(i),
        ),
    )
    return next((i for i in candidatos if _cabe(i, base, orcamento_max)), None)


def _proximo_degrau(
    pool: list[ItemEstoque], base: ItemEstoque, usos: frozenset[Uso], orcamento_max: Dinheiro | None
) -> Upsell | None:
    uso = _uso_do_motivo(usos)
    por_capacidade = _degrau_de_capacidade(pool, base, orcamento_max)
    if por_capacidade is not None:
        motivo = _MOTIVO_CAPACIDADE[uso].format(
            cap=por_capacidade.capacidade,
            mais=_mais_espaco(base.capacidade, por_capacidade.capacidade),
        )
        return Upsell(por_capacidade, motivo, "capacidade")
    por_modelo = _degrau_de_modelo(pool, base, orcamento_max)
    if por_modelo is not None:
        motivo = (
            f"o {_nome(por_modelo.modelo)} é o modelo logo acima na linha"
            + (_MOTIVO_MODELO_GANCHO[uso])
        )
        return Upsell(por_modelo, motivo, "modelo")
    return None


def _disponiveis(itens: Iterable[ItemEstoque], condicao: Condicao | None) -> list[ItemEstoque]:
    return [i for i in itens if i.disponivel and condicao in (None, i.condicao)]


def recomendar(
    itens: Iterable[ItemEstoque],
    orcamento_max: Dinheiro | None,
    uso: str | None = None,
    condicao: Condicao | None = None,
) -> Recomendacao | None:
    """O principal dentro do teto para o uso e o upsell; None se nao ha estoque nenhum.

    Com `orcamento_max=None` nao ha teto (quem chama costuma exigir um). Sem nada dentro do teto,
    o principal e o mais barato do estoque (`acima_do_orcamento=True`) e nao ha upsell.
    """
    pool = _disponiveis(itens, condicao)
    if not pool:
        return None
    usos = usos_de(uso)
    dentro = [i for i in pool if orcamento_max is None or i.preco_pix <= orcamento_max]
    if not dentro:
        mais_barato = min(pool, key=_chave_preco)
        return Recomendacao(
            mais_barato, _motivo_principal(mais_barato, usos, True), None, acima_do_orcamento=True
        )
    principal = _escolher_principal(dentro, usos)
    return Recomendacao(
        principal,
        _motivo_principal(principal, usos, False),
        _proximo_degrau(pool, principal, usos, None),
    )


def candidato_de_upgrade(
    itens: Iterable[ItemEstoque],
    atual: ItemEstoque,
    uso: str | None = None,
    orcamento_max: Dinheiro | None = None,
) -> Upsell | None:
    """O degrau acima do item escolhido (depois da ficha); nunca passa do orcamento do cliente."""
    pool = [i for i in _disponiveis(itens, None) if i.sku != atual.sku]
    return _proximo_degrau(pool, atual, usos_de(uso), orcamento_max)
