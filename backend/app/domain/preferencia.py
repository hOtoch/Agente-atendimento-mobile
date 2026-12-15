"""Sem preferencia ("tanto faz"): o campo tipado, o resolvedor puro e a deteccao na fala.

O cliente pode deixar a cor, o armazenamento ou a bateria a criterio da loja. O codigo escolhe
(nunca o LLM): cor com mais estoque, bateria mais alta, armazenamento de menor preco. Sem IO.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Iterable
from enum import StrEnum

from app.domain.catalogo import chave_cor
from app.domain.estoque import Condicao, ItemEstoque
from app.domain.valores import Dinheiro


class CampoPreferencia(StrEnum):
    """Campos que o cliente pode deixar em aberto ("tanto faz")."""

    COR = "cor"
    CAPACIDADE = "capacidade"
    BATERIA = "bateria"
    CONDICAO = "condicao"
    """"Tanto faz" ou pergunta ignorada na condicao (novo ou seminovo): vale a mais cara (037)."""
    DATA_COMPRA = "data_compra"
    """"Ainda nao sei" para a data da compra: conta como resposta (spec 023)."""


_APELIDOS: dict[str, CampoPreferencia] = {"armazenamento": CampoPreferencia.CAPACIDADE}


def campo_de(texto: str) -> CampoPreferencia:
    """'cor', 'capacidade' (ou 'armazenamento') e 'bateria'; ValueError para o resto."""
    nome = texto.strip().lower()
    if nome in _APELIDOS:
        return _APELIDOS[nome]
    try:
        return CampoPreferencia(nome)
    except ValueError:
        validos = ", ".join(c.value for c in CampoPreferencia)
        raise ValueError(f"campo sem preferencia invalido: {texto!r} (use {validos})") from None


def campos_de(textos: Iterable[str]) -> frozenset[CampoPreferencia]:
    return frozenset(campo_de(t) for t in textos)


# --- resolvedor -----------------------------------------------------------------------------


def _chave_cor(item: ItemEstoque) -> str:
    return chave_cor(item.cor, item.modelo) or (item.cor or "").strip().lower()


def _por_capacidade(itens: list[ItemEstoque]) -> list[ItemEstoque]:
    """So a capacidade do item de menor preco (empate: a menor capacidade)."""
    mais_barato = min(itens, key=lambda i: (i.preco_pix.valor, i.capacidade))
    return [i for i in itens if i.capacidade == mais_barato.capacidade]


def _por_cor(itens: list[ItemEstoque]) -> list[ItemEstoque]:
    """So a cor de maior quantidade somada em estoque (empate: ordem alfabetica da cor)."""
    unidades: dict[str, int] = {}
    nomes: dict[str, str] = {}
    for i in itens:
        chave = _chave_cor(i)
        unidades[chave] = unidades.get(chave, 0) + i.quantidade
        nomes[chave] = min(nomes.get(chave, "~"), _normalizar(i.cor or ""))  # nome que o cliente le
    escolhida = min(unidades, key=lambda cor: (-unidades[cor], nomes[cor], cor))
    return [i for i in itens if _chave_cor(i) == escolhida]


def _por_bateria(itens: list[ItemEstoque]) -> list[ItemEstoque]:
    """Novos ficam; dos seminovos, so os de maior bateria conhecida (sem dado so se ninguem tem)."""
    conhecidas = [i.bateria_pct for i in itens if i.bateria_pct is not None]
    if not conhecidas:
        return itens
    melhor = max(conhecidas)
    return [i for i in itens if i.condicao is Condicao.NOVO or i.bateria_pct == melhor]


def resolver_sem_preferencia(
    itens: Iterable[ItemEstoque],
    campos: Collection[CampoPreferencia],
    orcamento_max: Dinheiro | None = None,
) -> ItemEstoque | list[ItemEstoque]:
    """Aplica as escolhas do codigo aos campos que o cliente deixou em aberto.

    Ordem: capacidade (menor preco), cor (maior estoque), bateria (maior). So itens em estoque.
    Devolve o item quando sobra um so; senao a lista do que ficou (vazia sem estoque). Com
    `orcamento_max`, so entram os que cabem no teto (se nenhum couber, o teto e ignorado).
    """
    restantes = [i for i in itens if i.disponivel]
    if orcamento_max is not None:
        dentro = [i for i in restantes if i.preco_pix <= orcamento_max]
        restantes = dentro or restantes
    if restantes and CampoPreferencia.CAPACIDADE in campos:
        restantes = _por_capacidade(restantes)
    if restantes and CampoPreferencia.COR in campos:
        restantes = _por_cor(restantes)
    if restantes and CampoPreferencia.BATERIA in campos:
        restantes = _por_bateria(restantes)
    return restantes[0] if len(restantes) == 1 else restantes


# --- deteccao na fala -----------------------------------------------------------------------

_FRASES = re.compile(
    r"\b(?:tanto faz|qualquer (?:uma|um|cor|capacidade|armazenamento|bateria)"
    r"|nao importa|nao tenho preferencia|sem preferencia|pode ser qualquer|indiferente)\b"
)
_NAO_SEI_A_DATA = re.compile(
    r"\b(?:(?:ainda )?nao sei|nao tenho (?:data|previsao)|sem (?:data|previsao)|nao decidi)\b"
)
_TOPICOS: dict[CampoPreferencia, frozenset[str]] = {
    CampoPreferencia.COR: frozenset({"cor", "cores"}),
    CampoPreferencia.CAPACIDADE: frozenset({"capacidade", "armazenamento", "memoria", "giga"}),
    CampoPreferencia.BATERIA: frozenset({"bateria", "saude"}),
    CampoPreferencia.CONDICAO: frozenset({"condicao", "novo", "nova", "seminovo", "usado"}),
    CampoPreferencia.DATA_COMPRA: frozenset({"data", "quando", "dia", "previsao"}),
}
_OUTROS_TOPICOS = frozenset(
    {
        "preco", "valor", "pagamento", "pagar", "pix", "parcela", "parcelas", "cartao", "credito",
        "debito", "data", "dia", "entrega", "troca", "modelo", "desconto", "brinde", "retirada",
        "horario", "vezes",
    }
)  # fmt: skip
_CAPACIDADE_NUMERICA = re.compile(r"^\d+(?:gb|tb)$")
_PALAVRAS_ANTES = 3
_PALAVRAS_DEPOIS = 4


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sem_acento.lower()


def _palavras(trecho: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", trecho)


def _janela(texto: str, inicio: int, fim: int) -> list[str]:
    """Palavras da frase do 'tanto faz': ate 3 antes e 4 depois, sem passar de pontuacao."""
    antes = re.split(r"[,.;:!?\n]", texto[:inicio])[-1]
    depois = re.split(r"[,.;:!?\n]", texto[fim:])[0]
    return [
        *_palavras(antes)[-_PALAVRAS_ANTES:],
        *_palavras(texto[inicio:fim]),
        *_palavras(depois)[:_PALAVRAS_DEPOIS],
    ]


def _cita(palavras: list[str], campo: CampoPreferencia) -> bool:
    if campo is CampoPreferencia.CAPACIDADE and any(
        _CAPACIDADE_NUMERICA.match(p) for p in palavras
    ):
        return True
    return any(p in _TOPICOS[campo] for p in palavras)


def _cita_outro_assunto(palavras: list[str], campo: CampoPreferencia) -> bool:
    outros = {p for c, ps in _TOPICOS.items() if c is not campo for p in ps} | _OUTROS_TOPICOS
    return any(p in outros for p in palavras)


def sem_preferencia_em(
    texto: str, campo: CampoPreferencia | None = None, *, citando: bool = False
) -> bool:
    """O texto diz "tanto faz" / "qualquer uma" / "nao importa" para o campo?

    "Tanto faz o preco" nao vale para a cor: se a frase fala de outro assunto e nao do campo, e
    False. `citando=True` exige que o campo apareca na frase (para quando a pergunta nao e certa).
    Sem `campo`, basta a expressao de indiferenca.
    """
    normal = _normalizar(texto)
    frases = [_FRASES]
    if campo is CampoPreferencia.DATA_COMPRA:
        frases.append(_NAO_SEI_A_DATA)
    achados = sorted(
        (a for padrao in frases for a in padrao.finditer(normal)), key=lambda a: a.start()
    )
    for achado in achados:
        if campo is None:
            return True
        janela = _janela(normal, achado.start(), achado.end())
        if _cita(janela, campo):
            return True
        if not citando and not _cita_outro_assunto(janela, campo):
            return True
    return False
