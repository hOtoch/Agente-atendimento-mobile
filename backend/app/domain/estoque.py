"""Item de estoque, filtro puro de busca e resolucao do modelo pedido (sem IO)."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho


class Condicao(StrEnum):
    NOVO = "novo"
    SEMINOVO = "seminovo"


@dataclass(frozen=True, slots=True)
class ItemEstoque:
    """Unidade vendavel do estoque de uma loja.

    `bateria_pct` so existe para seminovo (0 a 100). `desatualizado` e marcado pelo
    decorator de resiliencia quando o dado veio de cache/fallback.
    """

    sku: str
    modelo: ModeloAparelho
    capacidade: Capacidade
    cor: str | None
    condicao: Condicao
    preco_pix: Dinheiro
    quantidade: int
    bateria_pct: int | None = None
    desatualizado: bool = False

    def __post_init__(self) -> None:
        if self.quantidade < 0:
            raise ValueError(f"quantidade nao pode ser negativa: {self.quantidade}")
        if self.bateria_pct is not None:
            if self.condicao is not Condicao.SEMINOVO:
                raise ValueError("bateria_pct so se aplica a seminovo")
            if not 0 <= self.bateria_pct <= 100:
                raise ValueError(f"bateria_pct fora de 0..100: {self.bateria_pct}")

    @property
    def disponivel(self) -> bool:
        return self.quantidade > 0


@dataclass(frozen=True, slots=True)
class BateriaDaCor:
    """A bateria dos seminovos de uma cor: percentuais distintos, do maior para o menor.
    Vazia = a cor tem seminovo, mas o cadastro nao traz o dado (o vendedor confirma na loja)."""

    cor: str
    baterias: tuple[int, ...]


def baterias_por_cor(itens: Iterable[ItemEstoque]) -> tuple[BateriaDaCor, ...]:
    """Bateria dos seminovos com unidade, por cor (spec 050: a IA citava a bateria sem dizer de
    qual cor, e negou o dado de uma cor que o tinha).

    A ordem e a da lista de cores (mais unidades primeiro, contando todos os itens passados;
    empate pela ordem de entrada) e o nome e o que o cliente le ("Preto", "White Titanium").
    Cor nao informada nao entra: nao e opcao para o cliente."""
    # `catalogo` e `cores` importam este modulo: o import fica aqui para nao fechar o ciclo
    from app.domain.catalogo import chave_cor, normalizar_cor
    from app.domain.cores import cor_ao_cliente

    lista = list(itens)
    nomes: dict[str, str] = {}
    unidades: dict[str, int] = {}
    baterias: dict[str, set[int]] = {}
    for i in lista:
        if i.cor is None or not normalizar_cor(i.cor, i.modelo).informada:
            continue
        chave = chave_cor(i.cor, i.modelo)
        comum = cor_ao_cliente(i.cor)
        nomes.setdefault(chave, comum[:1].upper() + comum[1:])
        unidades[chave] = unidades.get(chave, 0) + i.quantidade
        if i.condicao is Condicao.SEMINOVO and i.disponivel:
            achadas = baterias.setdefault(chave, set())
            if i.bateria_pct is not None:
                achadas.add(i.bateria_pct)
    ordem = sorted((c for c in nomes if c in baterias), key=lambda c: -unidades[c])
    return tuple(BateriaDaCor(nomes[c], tuple(sorted(baterias[c], reverse=True))) for c in ordem)


@dataclass(frozen=True, slots=True)
class MapeamentoSku:
    """Traducao de um SKU do ERP (da loja) para o modelo do dominio."""

    sku_externo: str
    modelo: ModeloAparelho
    capacidade: Capacidade
    cor: str | None
    condicao: Condicao


def _norm_cor(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def filtrar(
    itens: Iterable[ItemEstoque],
    modelo: str | ModeloAparelho,
    capacidade: Capacidade | None = None,
    cor: str | None = None,
) -> list[ItemEstoque]:
    """Itens disponiveis do modelo (busca tolerante), opcionalmente por capacidade e cor.

    Texto de `modelo` e normalizado por `ModeloAparelho.de` (ValueError se vazio);
    `cor` ignora acento e caixa. Preserva a ordem de entrada.
    """
    alvo = modelo if isinstance(modelo, ModeloAparelho) else ModeloAparelho.de(modelo)
    cor_alvo = _norm_cor(cor) if cor is not None else None
    return [
        i
        for i in itens
        if i.disponivel
        and i.modelo == alvo
        and (capacidade is None or i.capacidade == capacidade)
        and (cor_alvo is None or (i.cor is not None and _norm_cor(i.cor) == cor_alvo))
    ]


@dataclass(frozen=True, slots=True)
class ModeloResolvido:
    modelo: ModeloAparelho


@dataclass(frozen=True, slots=True)
class ModeloAmbiguo:
    """O texto casa com mais de um modelo do estoque: o cliente precisa escolher."""

    candidatos: tuple[ModeloAparelho, ...]


@dataclass(frozen=True, slots=True)
class ModeloForaDoEstoque:
    """Nem iPhone conhecido nem modelo que a loja tenha no estoque."""


ResolucaoModelo = ModeloResolvido | ModeloAmbiguo | ModeloForaDoEstoque


def _chave_modelo(texto: str) -> str:
    """Forma comparavel: sem acento, caixa, espacos e separadores."""
    ascii_ = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", ascii_)


def _chaves(modelo: ModeloAparelho) -> tuple[str, ...]:
    """Chaves de busca do modelo: o nome, a marca + nome e o nome sem a marca que ele ja traz
    ("Xiaomi Redmi Note 13" tambem casa com "Redmi", spec 062)."""
    nome = _chave_modelo(modelo.nome)
    marca = _chave_modelo(modelo.marca)
    chaves = [nome, _chave_modelo(f"{modelo.marca} {modelo.nome}")]
    if marca and nome.startswith(marca) and len(nome) > len(marca):
        chaves.append(nome[len(marca) :])
    return tuple(chaves)


def _casa(chave: str, alvo: str, exato: bool) -> bool:
    return chave == alvo if exato else chave.startswith(alvo)


def resolver_modelo(texto: str, modelos_do_estoque: Iterable[ModeloAparelho]) -> ResolucaoModelo:
    """Modelo que o cliente pediu -> modelo da loja.

    iPhone conhecido vale sempre (mesmo sem estoque). Fora isso, casa com os modelos do estoque,
    com ou sem a marca na frente: nome exato antes de comeco do nome. Mais de um candidato e
    ambiguo; nenhum e `ModeloForaDoEstoque`. Texto que e so a marca ("iPhone", "um iphone",
    "celular Samsung": `so_marca`) casa com todos os modelos dela (spec 060).
    """
    modelos = list(dict.fromkeys(modelos_do_estoque))
    # antes do iPhone conhecido: "iPhone seminovo" nao e o "iPhone SE" (a chave comeca por "se")
    marca = so_marca(texto)
    if marca is not None:
        da_marca = tuple(m for m in modelos if m.marca.casefold() == marca.casefold())
        if len(da_marca) == 1:
            return ModeloResolvido(da_marca[0])
        return ModeloAmbiguo(da_marca) if da_marca else ModeloForaDoEstoque()
    try:
        pedido = ModeloAparelho.de(texto)
    except ValueError:
        return ModeloForaDoEstoque()
    if pedido.conhecido:
        return ModeloResolvido(pedido)
    alvo = _chave_modelo(texto)
    if not alvo:
        return ModeloForaDoEstoque()
    for exato in (True, False):
        candidatos = tuple(m for m in modelos if any(_casa(k, alvo, exato) for k in _chaves(m)))
        if len(candidatos) == 1:
            return ModeloResolvido(candidatos[0])
        if candidatos:
            return ModeloAmbiguo(candidatos)
    return ModeloForaDoEstoque()


MAX_MODELOS_OFERECIDOS: Final = 3
"""Nenhuma lista de modelos que a IA recebe passa disso (spec 060)."""

# o artigo "a" fica de fora: "Galaxy A" e uma linha, nao so a marca
_ARTIGOS_E_GENERICAS: Final = frozenset(
    {
        "um", "uma", "uns", "umas", "o", "os", "as", "de", "do", "da", "dos", "das",
        "celular", "celulares", "aparelho", "aparelhos", "modelo", "modelos", "smartphone",
        "smartphones",
    }
)  # fmt: skip


# palavras de condicao que o cliente cola na marca ("iPhone seminovo"); "semi" sozinho tambem
_NOVO: Final = frozenset(
    {"novo", "nova", "novos", "novas", "lacrado", "lacrada", "lacrados", "lacradas"}
)
_SEMINOVO: Final = frozenset(
    {
        "seminovo", "seminova", "seminovos", "seminovas",
        "usado", "usada", "usados", "usadas",
    }
)  # fmt: skip
_LINHAS_DE_MARCA: Final = frozenset({"redmi", "poco"})
"""Linhas que o catalogo trata como Xiaomi, mas que sao uma linha: "Redmi" nao e so a marca."""


def _palavras(texto: str) -> list[str]:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z0-9]+", re.sub(r"\bsemi\s+novo", "seminovo", sem_acento))


def condicao_citada(texto: str) -> Condicao | None:
    """A condicao que o cliente disse junto do aparelho (spec 062).

    novo e lacrado dao NOVO; seminovo, "semi novo" e usado dao SEMINOVO. Sem nenhuma, ou com as
    duas no texto ("novo ou seminovo"), devolve None.
    """
    palavras = set(_palavras(texto))
    novo, seminovo = bool(palavras & _NOVO), bool(palavras & _SEMINOVO)
    if novo == seminovo:
        return None
    return Condicao.NOVO if novo else Condicao.SEMINOVO


def so_marca(texto: str) -> str | None:
    """A marca, quando o texto e so ela (spec 060, caso real de 2026-12-18).

    "iPhone", "um iphone", "Samsung", "galaxy" e "celular Samsung" sao so a marca; "iPhone 15",
    "Galaxy S" e "A15" citam um modelo (ou uma linha) e devolvem None, como o texto sem marca. Usa
    `catalogo.inferir_marca` e ignora artigos e "celular", "aparelho", "modelo" e "smartphone".
    Spec 062: ignora tambem a condicao ("iPhone seminovo", "iPhone novo", "iphone usado") e o
    plural da marca ("iphones"); "Redmi" e "Poco" sao linhas, nao so a marca: devolvem None.
    """
    # `catalogo` importa este modulo: o import fica aqui para nao fechar o ciclo
    from app.domain.catalogo import inferir_marca

    palavras: list[str] = []
    for p in _palavras(texto):
        if p in _ARTIGOS_E_GENERICAS or p in _NOVO or p in _SEMINOVO or p == "semi":
            continue
        if p.endswith("s") and inferir_marca(p[:-1]) is not None:
            p = p[:-1]
        palavras.append(p)
    marca = inferir_marca(" ".join(palavras))
    if marca is None or any(inferir_marca(p) != marca for p in palavras):
        return None
    if _LINHAS_DE_MARCA & set(palavras):
        return None
    return marca


def mais_novos(
    modelos: Sequence[ModeloAparelho],
    precos: Mapping[ModeloAparelho, Dinheiro],
    n: int = MAX_MODELOS_OFERECIDOS,
) -> list[ModeloAparelho]:
    """Os `n` modelos mais novos, sem repetir (spec 060).

    Maior ano de lancamento primeiro (`catalogo.ano_lancamento`; sem ano, no fim); no empate, o
    maior preco no estoque (`precos`, o maior `preco_pix` disponivel do modelo; sem preco, por
    ultimo) e, depois, o nome. O numero do modelo nao serve: nao se compara entre linhas (A21 e
    S24).
    """
    from app.domain.catalogo import ano_lancamento

    unicos = list(dict.fromkeys(modelos))

    # tres passes estaveis, do criterio menos importante ao mais: nome, preco e ano
    unicos.sort(key=lambda m: m.nome)
    unicos.sort(key=lambda m: precos.get(m, Dinheiro.zero()), reverse=True)
    unicos.sort(key=lambda m: (ano_lancamento(m) is None, -(ano_lancamento(m) or 0)))
    return unicos[:n]
