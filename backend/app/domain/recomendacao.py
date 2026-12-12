"""Recomendacao consultiva: tres opcoes em volta do orcamento do cliente (sem IO).

O codigo decide, o LLM so apresenta:
- `parse_orcamento`: "ate 2.500", "2,5 mil", "R$ 2500" -> `Dinheiro`.
- `recomendar`: o principal e o aparelho que mais se aproxima do orcamento sem passar dele (empate:
  o modelo mais novo, depois o novo). Junto vao duas alternativas, os vizinhos de preco: a proxima
  opcao mais cara (`acima`, ate `ACIMA_DO_ORCAMENTO_MAX_PCT` alem do orcamento) e a proxima mais
  barata (`abaixo`). O `acima` so existe como degrau real do principal (mais capacidade do mesmo
  aparelho ou modelo mais novo da mesma linha; entre os dois, o mais barato); sem degrau, fica
  vazio. Cada opcao e um aparelho diferente (modelo, capacidade e condicao; a cor nao conta).
  Uso "fotos" prefere 128GB ou mais; o motivo de cada opcao e ligado ao uso.
- Marca e preco (spec 024): quem pede uma marca so recebe itens dela (`marca`); o "mais em conta"
  (a lista de entrada sem orcamento) so aparece quando o cliente falou de preco baixo
  (`pede_barato`).
- `candidato_de_upgrade`: depois da ficha, o proximo degrau do item escolhido (mesmo modelo e
  condicao com a proxima capacidade, ou o modelo logo acima na linha), ate `UPSELL_MAX_PCT` acima
  dele, da mesma marca e sem passar do orcamento.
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
"""O upgrade depois da ficha custa no maximo 25% a mais que o item escolhido."""
ACIMA_DO_ORCAMENTO_MAX_PCT: Final = Decimal("0.15")
"""A opcao "um pouco acima" (e a busca do estoque) vai ate 15% alem do orcamento do cliente."""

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


_PEDE_BARATO = re.compile(
    r"\bbarat\w*"
    r"|\b(?:mais|bem|algo|aparelho|celular|preco|valor|opcao|opcoes) em conta\b"
    r"|\beconomic\w*|\bsimples\b|\bacessivel\b|\bpreco baixo\b|\bmenor preco\b"
    r"|\bgastar (?:pouco|o minimo)\b"
    r"|\bnao (?:quero|posso|da pra|vou) gastar muito\b"
)
_NEGA_BARATO = re.compile(
    r"\bnao (?:quero|preciso|precisa|curto|gosto de|e|eh)\b[^.,;!?]{0,20}"
    r"\b(?:barat\w*|economic\w*|simples|em conta)\b"
)


def pede_barato(texto: str) -> bool:
    """O cliente falou de preco baixo ("mais em conta", "barato", "nao quero gastar muito")?

    So isso autoriza oferecer as opcoes mais em conta sem orcamento.
    "Nao quero um barato" nao conta.
    """
    normal = _sem_acento(texto)
    if _NEGA_BARATO.search(normal):
        return False
    return _PEDE_BARATO.search(normal) is not None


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
class Alternativa:
    """Uma das opcoes ao lado do principal, com o motivo que a IA apresenta."""

    item: ItemEstoque
    motivo: str


@dataclass(frozen=True, slots=True)
class Recomendacao:
    principal: ItemEstoque
    motivo: str
    acima: Alternativa | None = None
    """O degrau real acima do principal (pode passar do orcamento em ate 15%); None sem degrau."""
    abaixo: Alternativa | None = None
    """A proxima opcao mais barata."""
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


def _para_o_uso(pool: list[ItemEstoque], usos: frozenset[Uso]) -> list[ItemEstoque]:
    if Uso.FOTOS in usos:
        return [i for i in pool if i.capacidade >= CAPACIDADE_MINIMA_FOTOS] or pool
    return pool


def _escolher_principal(dentro: list[ItemEstoque]) -> ItemEstoque:
    """O mais proximo do orcamento (o maior preco dentro dele); empate: `_chave_principal`."""
    maior = max(i.preco_pix for i in dentro)
    return min((i for i in dentro if i.preco_pix == maior), key=_chave_principal)


def _aparelho(item: ItemEstoque) -> tuple[ModeloAparelho, Capacidade, Condicao]:
    """O que distingue uma opcao de outra para o cliente (a cor nao conta)."""
    return item.modelo, item.capacidade, item.condicao


_MOTIVO_PRINCIPAL: Final[dict[Uso | None, str]] = {
    Uso.FOTOS: "aproveita bem o orçamento e tem {cap} para guardar as fotos",
    Uso.JOGOS: "aproveita bem o orçamento, com desempenho para os jogos",
    Uso.TRABALHO: "aproveita bem o orçamento para o dia a dia de trabalho",
    Uso.PRESENTE: "aproveita bem o orçamento, um presente que agrada",
    None: "é o que mais aproveita o seu orçamento",
}
_MOTIVO_ABAIXO = "uma opção mais em conta"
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


def _cabe(
    candidato: ItemEstoque,
    base: ItemEstoque,
    orcamento_max: Dinheiro | None,
    limitar_upsell: bool = True,
) -> bool:
    return (
        base.preco_pix < candidato.preco_pix
        and (not limitar_upsell or candidato.preco_pix <= _teto_do_upsell(base))
        and (orcamento_max is None or candidato.preco_pix <= orcamento_max)
        and candidato.modelo.marca == base.modelo.marca
    )


def _degrau_de_capacidade(
    pool: list[ItemEstoque],
    base: ItemEstoque,
    orcamento_max: Dinheiro | None,
    limitar_upsell: bool = True,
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
    return next((i for i in candidatos if _cabe(i, base, orcamento_max, limitar_upsell)), None)


def _chave_preco(item: ItemEstoque) -> tuple[Decimal, str]:
    return item.preco_pix.valor, item.sku


def _degrau_de_modelo(
    pool: list[ItemEstoque],
    base: ItemEstoque,
    orcamento_max: Dinheiro | None,
    limitar_upsell: bool = True,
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
    return next((i for i in candidatos if _cabe(i, base, orcamento_max, limitar_upsell)), None)


def _upsell_de_capacidade(base: ItemEstoque, item: ItemEstoque, uso: Uso | None) -> Upsell:
    motivo = _MOTIVO_CAPACIDADE[uso].format(
        cap=item.capacidade, mais=_mais_espaco(base.capacidade, item.capacidade)
    )
    return Upsell(item, motivo, "capacidade")


def _upsell_de_modelo(item: ItemEstoque, uso: Uso | None) -> Upsell:
    motivo = f"o {_nome(item.modelo)} é o modelo logo acima na linha" + _MOTIVO_MODELO_GANCHO[uso]
    return Upsell(item, motivo, "modelo")


def _proximo_degrau(
    pool: list[ItemEstoque], base: ItemEstoque, usos: frozenset[Uso], orcamento_max: Dinheiro | None
) -> Upsell | None:
    uso = _uso_do_motivo(usos)
    por_capacidade = _degrau_de_capacidade(pool, base, orcamento_max)
    if por_capacidade is not None:
        return _upsell_de_capacidade(base, por_capacidade, uso)
    por_modelo = _degrau_de_modelo(pool, base, orcamento_max)
    return None if por_modelo is None else _upsell_de_modelo(por_modelo, uso)


def _degrau_real_acima(
    pool: list[ItemEstoque], principal: ItemEstoque, usos: frozenset[Uso], teto: Dinheiro
) -> Upsell | None:
    """O degrau real do principal ate o teto (sem o limite de 25% do upsell); o mais barato."""
    uso = _uso_do_motivo(usos)
    degraus: list[Upsell] = []
    por_capacidade = _degrau_de_capacidade(pool, principal, teto, limitar_upsell=False)
    if por_capacidade is not None:
        degraus.append(_upsell_de_capacidade(principal, por_capacidade, uso))
    por_modelo = _degrau_de_modelo(pool, principal, teto, limitar_upsell=False)
    if por_modelo is not None:
        degraus.append(_upsell_de_modelo(por_modelo, uso))
    return min(degraus, key=lambda d: _chave_preco(d.item), default=None)


def da_marca(itens: Iterable[ItemEstoque], marca: str | None) -> list[ItemEstoque]:
    """Os itens da marca pedida (sem diferenciar maiusculas); sem marca, todos."""
    if marca is None:
        return list(itens)
    alvo = marca.strip().casefold()
    return [i for i in itens if i.modelo.marca.casefold() == alvo]


def _disponiveis(
    itens: Iterable[ItemEstoque], condicao: Condicao | None, marca: str | None = None
) -> list[ItemEstoque]:
    return da_marca([i for i in itens if i.disponivel and condicao in (None, i.condicao)], marca)


def _mais_barato_proximo(pool: list[ItemEstoque], principal: ItemEstoque) -> ItemEstoque | None:
    """A proxima opcao mais barata que o principal, sem repetir o aparelho."""
    abaixo = [
        i
        for i in pool
        if _aparelho(i) != _aparelho(principal) and i.preco_pix < principal.preco_pix
    ]
    if not abaixo:
        return None
    maior = max(i.preco_pix for i in abaixo)
    return min((i for i in abaixo if i.preco_pix == maior), key=_chave_principal)


def recomendar(
    itens: Iterable[ItemEstoque],
    orcamento_max: Dinheiro | None,
    uso: str | None = None,
    condicao: Condicao | None = None,
    marca: str | None = None,
    pediu_barato: bool = False,
) -> Recomendacao | None:
    """O principal mais proximo do teto, o degrau real acima e o mais barato; None sem estoque.

    `marca`: so itens dela (o cliente pediu "um iPhone"; nada de outra marca nas alternativas).
    Com `orcamento_max=None` nao ha teto (quem chama costuma exigir um): o principal e o mais caro,
    ou o mais em conta se o cliente pediu algo barato (`pediu_barato`).
    Sem nada dentro do teto, o principal e o mais barato do estoque (`acima_do_orcamento=True`) e
    nao ha alternativas.
    """
    pool = _disponiveis(itens, condicao, marca)
    if not pool:
        return None
    usos = usos_de(uso)
    dentro = [i for i in pool if orcamento_max is None or i.preco_pix <= orcamento_max]
    if not dentro:
        mais_barato = min(pool, key=_chave_preco)
        return Recomendacao(
            mais_barato, _motivo_principal(mais_barato, usos, True), acima_do_orcamento=True
        )
    candidatos = _para_o_uso(pool, usos)
    dentro_do_uso = [i for i in candidatos if i in dentro] or dentro
    if orcamento_max is None and pediu_barato:
        principal = min(dentro_do_uso, key=_chave_preco)
    else:
        principal = _escolher_principal(dentro_do_uso)
    teto = principal.preco_pix if orcamento_max is None else orcamento_max
    acima = _degrau_real_acima(candidatos, principal, usos, teto * (1 + ACIMA_DO_ORCAMENTO_MAX_PCT))
    abaixo = _mais_barato_proximo(candidatos, principal)
    return Recomendacao(
        principal,
        _motivo_principal(principal, usos, False),
        acima=None if acima is None else Alternativa(acima.item, acima.motivo),
        abaixo=None if abaixo is None else Alternativa(abaixo, _MOTIVO_ABAIXO),
    )


ENTRADA_MAX: Final = 3
"""Sem orcamento: quantos modelos a lista de entrada traz."""


def sugestoes_de_entrada(
    itens: Iterable[ItemEstoque],
    condicao: Condicao | None,
    marca: str | None = None,
    pediu_barato: bool = False,
    maximo: int = ENTRADA_MAX,
) -> list[ItemEstoque]:
    """Sem orcamento (o cliente ignorou a pergunta): o item mais barato de ate `maximo` modelos.

    So da `marca` pedida. Com `pediu_barato` sao os modelos mais em conta; sem o pedido, nunca a
    lista dos mais baratos: vao os modelos mais novos (iPhone pela ordem de lancamento; marca sem
    ordem, os de maior preco, como no principal da recomendacao).
    """
    por_modelo: dict[ModeloAparelho, ItemEstoque] = {}
    for i in sorted(_disponiveis(itens, condicao, marca), key=_chave_preco):
        por_modelo.setdefault(i.modelo, i)
    modelos = list(por_modelo.values())
    if pediu_barato:
        modelos.sort(key=_chave_preco)
    else:
        modelos.sort(key=_chave_principal)
    return modelos[:maximo]


def teto_da_busca(orcamento_max: Dinheiro) -> Dinheiro:
    """Ate onde a busca do estoque vai: o orcamento mais a folga da opcao "um pouco acima"."""
    return orcamento_max * (1 + ACIMA_DO_ORCAMENTO_MAX_PCT)


def candidato_de_upgrade(
    itens: Iterable[ItemEstoque],
    atual: ItemEstoque,
    uso: str | None = None,
    orcamento_max: Dinheiro | None = None,
) -> Upsell | None:
    """O degrau acima do item escolhido (depois da ficha); nunca passa do orcamento do cliente."""
    pool = [i for i in _disponiveis(itens, None) if i.sku != atual.sku]
    return _proximo_degrau(pool, atual, usos_de(uso), orcamento_max)


# Nomes de marca para a marca *desejada*: os de `catalogo._MARCAS`, sem as palavras soltas que
# aparecem em fala comum ("de moto", "um poco menos", "edge") a nao ser com cara de modelo.
_MARCAS_DESEJADAS: tuple[tuple[str, str], ...] = (
    ("Apple", r"iphone|apple"),
    ("Samsung", r"samsung|galaxy"),
    ("Xiaomi", r"xiaomi|redmi|poco\s*[xfmc]\d+"),
    ("Motorola", r"motorola|moto\s*(?:g|e)\s*\d+|edge\s*\d+|razr"),
    ("Realme", r"realme"),
    ("Oppo", r"oppo"),
    ("Google", r"google|pixel"),
    ("Asus", r"asus|zenfone|rog phone"),
    ("Huawei", r"huawei"),
    ("Honor", r"honor"),
    ("OnePlus", r"oneplus"),
    ("Nokia", r"nokia"),
)
_QUALQUER_MARCA = "|".join(p for _, p in _MARCAS_DESEJADAS)
# O aparelho que o cliente ja tem ou da na troca: "tenho um Samsung", "meu iPhone 11", "uso iPhone",
# "meu celular atual e um iPhone", "na troca de um iPhone", "trocar meu Samsung por...". So a marca
# (e o modelo, "11", "s23 ultra") logo depois da posse sai; "pro meu filho" nao.
_MODELO_COLADO = r"(?:\s+(?:\w*\d\w*|pro|max|plus|ultra|mini|se|xr|xs|fe|lite)\b)*"
_MARCA_E_MODELO = rf"(?:{_QUALQUER_MARCA})\b(?:\s+(?:{_QUALQUER_MARCA})\b)*{_MODELO_COLADO}"
_ARTIGO = r"(?:(?:o|a|um|uma|meu|minha)\s+)?"
_DO_CLIENTE = re.compile(
    # "tenho um Samsung", "uso iPhone", "meu iPhone 11", "troco meu X", "dou um iPhone 11",
    # "na troca vai um X"
    rf"\b(?:tenho|tinha|uso|usava|meu|minha|troco|dou|na troca(?:\s+(?:vai|entra|fica|dou))?)\s+"
    rf"{_ARTIGO}{_MARCA_E_MODELO}"
    # "meu celular (atual) e um iPhone 11", "meu aparelho atual eh iphone"
    rf"|\b(?:meu|minha)\s+(?:celular|cel|aparelho|telefone|smartphone)(?:\s+atual)?\s+"
    rf"(?:e|eh|era|foi)\s+{_ARTIGO}{_MARCA_E_MODELO}"
    # "quero um Samsung na troca de um iPhone": com "de um", o iPhone e o aparelho dele
    rf"|\bna troca\s+(?:de|do|da)\s+(?:um|uma)\s+{_MARCA_E_MODELO}"
    # "o iPhone 12 fica/vai/entra na troca (do Samsung)": com o verbo, a marca e a dada
    rf"|{_MARCA_E_MODELO}(?:\s+[\w.]+){{0,3}}?\s+(?:vai|fica|entra)\s+(?:na|pra|para)\s+troca\b"
    # "aceita iPhone na troca?"; mas em "quero um Samsung na troca do meu iPhone" o X e o pedido
    rf"|{_MARCA_E_MODELO}(?:\s+[\w.]+){{0,3}}?\s+(?:na|pra|para)\s+troca\b"
    rf"(?!\s+(?:do|da|de|dos|das|dele|dela|com|pelo|pela)\b)"
)


@dataclass(frozen=True, slots=True)
class MarcaAmbigua:
    """O cliente citou duas marcas ou mais como pedido, sem nada que as separe ("iPhone ou
    Samsung, qual vale mais?"): o codigo nao escolhe, a IA pergunta qual ele quer."""

    marcas: tuple[str, ...]
    """Na ordem em que o cliente as disse."""


def marca_desejada(texto: str) -> str | MarcaAmbigua | None:
    """A marca que o cliente quer comprar, dita pelo nome ("um iPhone bom", "tem Samsung?").

    Revisao do PR #410: a marca do aparelho que ele ja tem ou da na troca ("tenho um Samsung
    A10 velho", "trocar meu Samsung por um iPhone") e palavras soltas ("de moto", "um poco
    menos") nao contam; "iPhone usado", "tem um iPhone?" e "pro meu filho" continuam valendo.
    SCRUM-139: "uso iPhone", "meu celular e um iPhone 11" e "na troca de um iPhone" tambem sao o
    aparelho dele; sobrando duas marcas diferentes, devolve `MarcaAmbigua` (na ordem dita)."""
    limpo = _DO_CLIENTE.sub(" ", _sem_acento(texto))
    achadas = sorted(
        (m.start(), marca)
        for marca, padrao in _MARCAS_DESEJADAS
        for m in re.finditer(rf"\b(?:{padrao})\b", limpo)
    )
    marcas = tuple(dict.fromkeys(marca for _, marca in achadas))
    if not marcas:
        return None
    return marcas[0] if len(marcas) == 1 else MarcaAmbigua(marcas)


def aparelhos_do_cliente(texto: str) -> tuple[str, ...]:
    """Os aparelhos que o cliente disse ter ou dar na troca, como ele escreveu (sem acento, em
    minuscula): "iphone 11", "galaxy s23 ultra". So a marca ("tenho um iPhone") vem sem modelo."""
    normal = _sem_acento(texto)
    achados = []
    for trecho in _DO_CLIENTE.finditer(normal):
        aparelho = re.search(_MARCA_E_MODELO, trecho.group())
        if aparelho is not None:
            achados.append(" ".join(aparelho.group().split()))
    return tuple(achados)
