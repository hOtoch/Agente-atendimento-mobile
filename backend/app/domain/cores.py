"""Cor na conversa: familia em portugues, nome ao cliente e cores pedidas/recusadas (spec 017).

Puro, sem IO. O CODIGO le a fala do cliente ("nada de preto", "tem rosa ou azul?") e decide quais
cores a busca oferece; a IA so conversa. Os nomes e apelidos vem de `domain/catalogo`.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from app.domain.catalogo import canonico_exato, chave_cor, familia_da_canonica, normalizar_cor
from app.domain.estoque import ItemEstoque

_EM_PORTUGUES: Final[dict[str, str]] = {
    "Black": "preto",
    "White": "branco",
    "Blue": "azul",
    "Red": "vermelho",
    "Green": "verde",
    "Yellow": "amarelo",
    "Pink": "rosa",
    "Purple": "roxo",
    "Orange": "laranja",
    "Silver": "prata",
    "Gold": "dourado",
    "Gray": "cinza",
    "Graphite": "grafite",
}
"""Cores comuns do cadastro (canonico -> como o cliente le). Nome proprio da Apple fica de fora."""


def familia_da_cor(cor: str) -> str | None:
    """Familia em portugues de uma cor do cadastro ou da fala: 'Pink'/'rosa' -> 'rosa',
    'Black'/'Space Black'/'preta' -> 'preto', 'Sierra Blue' -> 'azul'; None se nao tem familia
    ('Desert Titanium', 'Ultramarine') ou a cor nao foi informada."""
    cor_normalizada = normalizar_cor(cor)
    if not cor_normalizada.informada or not cor_normalizada.conhecida:
        return None
    return familia_da_canonica(cor_normalizada.nome)


def cor_ao_cliente(cor: str) -> str:
    """O nome que o cliente le: a familia quando o nome do cadastro e a cor comum ('Pink' ->
    'rosa', 'Black' -> 'preto', 'Blue' -> 'azul'); nome proprio fica igual ('Desert Titanium',
    'Sierra Blue')."""
    cor_normalizada = normalizar_cor(cor)
    if cor_normalizada.conhecida:
        comum = _EM_PORTUGUES.get(cor_normalizada.nome)
        if comum is not None:
            return comum
    return " ".join(cor.split())


def _primeira_maiuscula(texto: str) -> str:
    return texto[:1].upper() + texto[1:]


def lista_de_cores(itens: Sequence[ItemEstoque]) -> tuple[str, ...]:
    """Todas as cores informadas dos itens, sem repetir ('Black' e 'Preto' sao uma so), no nome
    que o cliente le e com a primeira letra maiuscula ('rosa' -> 'Rosa'; 'Desert Titanium' fica
    igual). Mais unidades primeiro; empate pela ordem de entrada. Cor nao informada nao entra.

    Rodada 4 (2026-12-09): as cores saiam numa frase, no maximo 3; agora vao todas, em lista."""
    unidades: dict[str, int] = {}
    nomes: dict[str, str] = {}
    for item in itens:
        if item.cor is None or not normalizar_cor(item.cor, item.modelo).informada:
            continue
        chave = chave_cor(item.cor, item.modelo)
        if chave not in nomes:
            nomes[chave] = _primeira_maiuscula(cor_ao_cliente(item.cor))
        unidades[chave] = unidades.get(chave, 0) + item.quantidade
    ordem = sorted(nomes, key=lambda chave: -unidades[chave])  # sorted e estavel: empate = entrada
    return tuple(nomes[chave] for chave in ordem)


def formatar_lista_cores(cores: Sequence[str]) -> str:
    """'- Preto\n- Azul\n- Rosa': uma cor por linha."""
    return "\n".join(f"- {cor}" for cor in cores)


def juntar_em_frase(opcoes: Sequence[str]) -> str:
    """'Preto e Branco'; 'Preto, Azul e Rosa'; uma opcao sai como esta; vazio, ''. E o jeito de o
    vendedor falar duas opcoes numa frase (spec 063); tres ou mais vao em lista."""
    if len(opcoes) <= 2:
        return " e ".join(opcoes)
    return f"{', '.join(opcoes[:-1])} e {opcoes[-1]}"


def cor_mais_barata(itens: Sequence[ItemEstoque], referencia: ItemEstoque) -> ItemEstoque | None:
    """O item de menor `preco_pix` com o mesmo modelo, capacidade e condicao da referencia, de
    outra cor e mais barato que ela; None se nao ha (a referencia ja e a mais barata)."""
    chave_referencia = chave_cor(referencia.cor, referencia.modelo)
    mais_barata: ItemEstoque | None = None
    for item in itens:
        if (
            item.modelo != referencia.modelo
            or item.capacidade != referencia.capacidade
            or item.condicao != referencia.condicao
            or chave_cor(item.cor, item.modelo) == chave_referencia
            or item.preco_pix >= referencia.preco_pix
        ):
            continue
        if mais_barata is None or item.preco_pix < mais_barata.preco_pix:
            mais_barata = item
    return mais_barata


@dataclass(frozen=True, slots=True)
class CoresDaFala:
    pedidas: tuple[str, ...]
    """Familias que o cliente pediu ('rosa', 'azul'), na ordem em que apareceram."""
    recusadas: tuple[str, ...]
    """Familias que o cliente recusou ('preto')."""


_PALAVRAS: Final = re.compile(r"[a-z0-9]+|[,.;!?]")
_CONECTORES: Final = frozenset({"ou", "nem", "e"})
_ENFEITES: Final = frozenset(
    {"o", "a", "os", "as", "de", "da", "do", "um", "uma", "essa", "esse", "cor", "tom", "nenhum"}
)
"""Palavras que podem ficar entre o "sem"/"menos"/"nao quero" e a cor."""
_NEGADORES: Final = frozenset({"sem", "menos", "exceto", "tirando"})
_VERBOS_DA_RECUSA: Final = frozenset(
    {
        "quero",
        "quer",
        "queria",
        "gosto",
        "gosta",
        "curto",
        "curte",
        "aceito",
        "aceita",
        "pode",
        "ser",
        "precisa",
    }
)
"""Tambem na 3a pessoa: "a mae dele nao gosta de preto" (#324)."""
_ACESSORIOS: Final = frozenset(
    {
        "capa",
        "capas",
        "capinha",
        "capinhas",
        "case",
        "pelicula",
        "peliculas",
        "cabo",
        "carregador",
        "fone",
        "fones",
        "pulseira",
        "caixa",
    }
)
"""Cor depois de um acessorio ("sem capinha preta") nao e cor do aparelho (#324)."""
_ENTRE_ACESSORIO_E_COR: Final = frozenset({"de", "da", "do", "na", "no", "cor"})
_NAO_TEM: Final = frozenset({"tem", "tinha", "ha", "existe", "teria", "seria", "vem", "da", "rola"})
"""Antes da cor: "tem azul nao?" e pergunta, nao recusa. Depois do "nao": "azul nao tem?" idem."""
_FIM_DO_NAO: Final = frozenset({",", ".", ";", "!", "quero", "gosto", "curto", "obrigado", "valeu"})


def _palavras(fala: str) -> list[str]:
    sem_acento = unicodedata.normalize("NFKD", fala).encode("ascii", "ignore").decode().lower()
    return _PALAVRAS.findall(sem_acento)


def _familia_da_palavra(palavra: str) -> str | None:
    canonico = canonico_exato(palavra)
    return None if canonico is None else familia_da_canonica(canonico)


def _de_acessorio(palavras: list[str], i: int) -> bool:
    """A cor em `i` e de um acessorio: 'capinha preta', 'pelicula da cor preta'."""
    k = i - 1
    while k >= 0 and palavras[k] in _ENTRE_ACESSORIO_E_COR:
        k -= 1
    return k >= 0 and palavras[k] in _ACESSORIOS


def _acrescenta(lista: list[str], familia: str) -> None:
    if familia not in lista:
        lista.append(familia)


def _recusadas_em_lista(palavras: list[str], i: int, recusadas: list[str]) -> int:
    """Depois de um negador em `i`: as cores seguintes ('preto nem branco') sao recusadas.
    O verbo so e enfeite antes da 1a cor ('nao quero preto') ou logo depois de um 'nem' ('nao
    quero preto nem quero branco'); no resto fecha a recusa ('nada de preto e quero rosa': rosa
    e pedida). Devolve onde parou."""
    j = i + 1
    viu_cor = False
    depois_do_nem = False
    while j < len(palavras):
        palavra = palavras[j]
        familia = _familia_da_palavra(palavra)
        if familia is not None:
            _acrescenta(recusadas, familia)
            viu_cor = True
            depois_do_nem = False
        elif palavra == "nem":
            depois_do_nem = True
        elif palavra in _VERBOS_DA_RECUSA:
            if viu_cor and not depois_do_nem:
                break
        elif palavra not in (_ENFEITES | _CONECTORES):
            break
        j += 1
    return j


def _negador_em(palavras: list[str], i: int) -> bool:
    palavra = palavras[i]
    seguinte = palavras[i + 1] if i + 1 < len(palavras) else ""
    if palavra in _NEGADORES:
        return True
    if palavra == "nada" and seguinte == "de":
        return True
    return palavra == "nao" and seguinte in _VERBOS_DA_RECUSA


def _recusa_depois_da_cor(palavras: list[str], i: int) -> bool:
    """'preto nao', 'preto nao, quero rosa'; nao 'tem azul nao?' nem 'azul nao tem?'."""
    if i + 1 >= len(palavras) or palavras[i + 1] != "nao":
        return False
    if i > 0 and palavras[i - 1] in _NAO_TEM:
        return False
    depois = palavras[i + 2] if i + 2 < len(palavras) else ","
    return depois in _FIM_DO_NAO


def cores_da_fala(fala: str) -> CoresDaFala:
    """'tem rosa ou azul?' -> pedidas (rosa, azul); 'nada de preto', 'sem preto', 'nao quero
    preto', 'menos preto', 'preto nao' -> recusadas (preto). 'tanto faz' -> vazio."""
    palavras = _palavras(fala)
    pedidas: list[str] = []
    recusadas: list[str] = []
    i = 0
    while i < len(palavras):
        if _negador_em(palavras, i):
            i = _recusadas_em_lista(palavras, i, recusadas)
            continue
        familia = _familia_da_palavra(palavras[i])
        if familia is not None and not _de_acessorio(palavras, i):
            if _recusa_depois_da_cor(palavras, i):
                _acrescenta(recusadas, familia)
            else:
                _acrescenta(pedidas, familia)
        i += 1
    pedidas = [f for f in pedidas if f not in recusadas]
    return CoresDaFala(pedidas=tuple(pedidas), recusadas=tuple(recusadas))


def sem_cores_recusadas(
    itens: Sequence[ItemEstoque], recusadas: Sequence[str]
) -> list[ItemEstoque]:
    """Os itens sem as cores que o cliente recusou ("nada de preto"; `recusadas` sao familias em
    portugues). Se so sobram as recusadas, devolve todos: e o que a loja tem (o mesmo criterio do
    `consultar_estoque`). Revisao do PR #393: a cor recusada entrava na decisao do preco."""
    if not recusadas:
        return list(itens)
    aceitos = [i for i in itens if not (i.cor and familia_da_cor(i.cor) in recusadas)]
    return aceitos or list(itens)
