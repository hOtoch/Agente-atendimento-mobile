"""Registro (jeito de escrever) e perfil comportamental do cliente. Dominio puro, sem IO.

O tom do cliente vem antes do tom da loja: o CODIGO detecta o registro a cada mensagem por
heuristica (nao e o LLM que decide) e a mensagem de estado do turno diz ao LLM como falar.

- `detectar_registro` tem histerese: mensagem curta e neutra ("ok", "128") mantem o registro
  anterior e uma abreviacao solta nao rebaixa quem ja escreve em giria.
- O perfil comportamental e sugerido pelo LLM; `aplicar_perfil` so grava com confianca minima,
  depois de algumas mensagens e com no maximo uma troca por conversa.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum


class Registro(StrEnum):
    FORMAL = "formal"
    NEUTRO = "neutro"
    INFORMAL = "informal"
    GIRIA = "giria"


class PerfilCliente(StrEnum):
    """Os quatro perfis do metodo de vendas da Power, com nomes nossos."""

    DIRETO = "direto"
    COMUNICATIVO = "comunicativo"
    CAUTELOSO = "cauteloso"
    DETALHISTA = "detalhista"
    INDEFINIDO = "indefinido"


LIMITE_CONFIANCA = 0.7
MIN_MENSAGENS_PERFIL = 2
MAX_TROCAS_PERFIL = 1


# --- deteccao do registro --------------------------------------------------------------------


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in sem_acento if not unicodedata.combining(c)).lower()


def _palavras(*termos: str) -> re.Pattern[str]:
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(termos) + r")(?![a-z0-9])")


_FORMAL = _palavras(
    "senhor",
    "senhora",
    "gostaria",
    "poderia",
    "prezado",
    "prezada",
    "por gentileza",
    "cordialmente",
    "atenciosamente",
    "agradeco",
    "desde ja",
)
_SAUDACAO = _palavras("bom dia", "boa tarde", "boa noite")
_GIRIA = _palavras(
    "salve",
    "mano",
    "mana",
    "mlk",
    "mlq",
    "bora",
    "tmj",
    "fmz",
    "truta",
    "vei",
    "brother",
    "mina",
    "slc",
    "e ai",
    "eai",
    "eae",
    "fala ai",
)
_INFORMAL = _palavras(
    "vc",
    "vcs",
    "pq",
    "hj",
    "qnt",
    "qto",
    "tb",
    "tbm",
    "td",
    "blz",
    "vlw",
    "obg",
    "ta",
    "ne",
    "opa",
    "msm",
    "mt",
    "mto",
    "dps",
    "aq",
    "cmg",
    "kk+",
    "rs+",
)
_LETRA = re.compile(r"[^\W\d_]")
_PONTUACAO_INTERNA = re.compile(r"[,.;:] ")


def _pontuacao_cuidada(texto: str) -> bool:
    """Comeca em maiuscula, termina com ponto e tem pontuacao no meio."""
    t = texto.strip()
    letra = _LETRA.search(t)
    if letra is None or not letra.group().isupper() or t[-1] not in ".?!":
        return False
    return _PONTUACAO_INTERNA.search(t) is not None


def detectar_registro(texto: str, anterior: Registro | None) -> Registro:
    """Registro de UMA mensagem do cliente, com histerese em relacao ao `anterior`."""
    norm = _normalizar(texto)
    formal = len(_FORMAL.findall(norm)) > 0
    if not formal and _SAUDACAO.search(norm) and _pontuacao_cuidada(texto):
        formal = True  # saudacao completa + pontuacao cuidada
    giria = _GIRIA.search(norm) is not None
    informal = _INFORMAL.search(norm) is not None

    if formal and not giria:
        return Registro.FORMAL
    if giria and not formal:
        return Registro.GIRIA
    if formal and giria:
        return anterior or Registro.INFORMAL
    if informal:
        if anterior in (Registro.INFORMAL, Registro.GIRIA):
            return anterior  # uma abreviacao nao rebaixa quem ja escreve em giria
        return Registro.INFORMAL
    return anterior or Registro.NEUTRO


_EMOJI = re.compile("[\U0001f300-\U0001faff\U0001f000-\U0001f2ff☀-➿⭐⭕❤✅❌]")


def usa_emoji(texto: str) -> bool:
    return _EMOJI.search(texto) is not None


# --- vocativo: como o cliente chama a IA ------------------------------------------------------

_VOCATIVOS: dict[str, str] = {
    "irmao": "irmão",
    "irmaozinho": "irmão",
    "irmaozao": "irmão",
    "irma": "irmã",
    "mano": "mano",
    "mana": "mana",
    "parceiro": "parceiro",
    "parceira": "parceira",
    "parca": "parça",
    "brother": "brother",
    "bro": "bro",
    "amigo": "amigo",
    "amiga": "amiga",
    "chefe": "chefe",
    "patrao": "patrão",
    "patroa": "patroa",
}
_PALAVRA_VOCATIVO = "|".join(sorted(_VOCATIVOS, key=len, reverse=True))
_SAUDACAO_ANTES = (
    r"(?:salve|fala|oi|ola|opa|eai|e ai|eae|bom dia|boa tarde|boa noite|valeu|vlw|fechou|"
    r"beleza|blz|tmj|obrigad[oa]|show)"
)
_APOS_SAUDACAO = re.compile(
    rf"\b{_SAUDACAO_ANTES}[\s,!]+(?:(?:meu|minha)\s+)?(?P<v>{_PALAVRA_VOCATIVO})\b"
)
_NO_FIM_DA_FRASE = re.compile(
    rf"(?P<antes>(?:\w+\s+){{0,2}})(?P<v>{_PALAVRA_VOCATIVO})(?=\s*(?:[,.!?]|kk|rs|$))"
)
_ANTES_DE_PESSOA = frozenset(
    {"pro", "pra", "para", "do", "da", "de", "o", "a", "com", "seu", "sua", "um", "uma"}
)
"""Palavra antes que faz do nome uma pessoa citada ("pro meu irmao"), nao um vocativo."""


def _e_pessoa_citada(antes: list[str]) -> bool:
    """`antes`: as palavras antes do nome. "meu/minha" olha a palavra anterior a ele."""
    if antes and antes[-1] in ("meu", "minha"):
        antes = antes[:-1]
    return bool(antes) and antes[-1] in _ANTES_DE_PESSOA


def vocativo(texto: str) -> str | None:
    """Como o cliente chama a IA ("salve irmaozinho", "no maximo irmao"): a forma a espelhar.

    Conta logo depois de uma saudacao ("fala irmao", "valeu meu patrao") ou no fim de uma frase
    sem preposicao/artigo antes ("uns 3 mil no maximo irmao"); "pro meu irmao" e uma pessoa.
    """
    normal = _normalizar(texto)
    achado = _APOS_SAUDACAO.search(normal)
    if achado is not None:
        return _VOCATIVOS[achado.group("v")]
    for m in _NO_FIM_DA_FRASE.finditer(normal):
        if not _e_pessoa_citada(m.group("antes").split()):
            return _VOCATIVOS[m.group("v")]
    return None


_FAMILIAS_VOCATIVO: tuple[tuple[str, ...], ...] = (
    ("irmão", "mano", "parceiro", "brother", "cara"),
    ("irmã", "mana", "parceira"),
    ("chefe", "patrão"),
    ("patroa", "chefe"),
    ("amigo", "meu amigo"),
    ("amiga", "minha amiga"),
)
_FAMILIA_DA_PALAVRA: dict[str, tuple[str, ...]] = {
    **{palavra: _FAMILIAS_VOCATIVO[0] for palavra in ("irmão", "mano", "parceiro", "brother")},
    "parça": _FAMILIAS_VOCATIVO[0],
    "bro": _FAMILIAS_VOCATIVO[0],
    **{palavra: _FAMILIAS_VOCATIVO[1] for palavra in ("irmã", "mana", "parceira")},
    **{palavra: _FAMILIAS_VOCATIVO[2] for palavra in ("chefe", "patrão")},
    "patroa": _FAMILIAS_VOCATIVO[3],
    "amigo": _FAMILIAS_VOCATIVO[4],
    "amiga": _FAMILIAS_VOCATIVO[5],
}
"""Gírias parecidas por palavra do cliente ("cara" so existe aqui, na saida: nao e detectada)."""
RESPOSTAS_POR_VOCATIVO = 3
"""Um vocativo a cada tres respostas da IA (nunca em duas seguidas)."""


def _sequencia_do_vocativo(usado: str) -> tuple[str, ...]:
    """A palavra do cliente primeiro; o resto da familia na ordem, sem repetir."""
    familia = _FAMILIA_DA_PALAVRA.get(usado, ())
    return (usado, *(p for p in familia if p != usado))


def vocativo_da_resposta(vocativo: str, indice: int) -> str | None:
    """Palavra a usar na resposta de numero `indice` (0 = a 1a depois de detectado), ou None.

    So `indice % 3 == 0` leva vocativo; a palavra alterna pela familia do que o cliente usou.
    """
    if indice % RESPOSTAS_POR_VOCATIVO != 0:
        return None
    sequencia = _sequencia_do_vocativo(vocativo)
    return sequencia[(indice // RESPOSTAS_POR_VOCATIVO) % len(sequencia)]


@dataclass(frozen=True, slots=True)
class VocativoDaResposta:
    """O cliente tem vocativo; `palavra` e a da vez (None: nesta resposta nao vai nenhuma)."""

    palavra: str | None


# --- linha da mensagem de estado ---------------------------------------------------------------

_BASE_REGISTRO: dict[Registro, str] = {
    Registro.GIRIA: (
        "Cliente escreve em gíria: espelhe o jeito dele, sem palavrão, mensagens curtas, "
        "sem saudação formal. Escreva como ele: 'pra', 'tá', 'fechou', 'beleza', repetindo as "
        "palavras que ele usa. Evite 'Olá', 'disponível', 'gostaria' e frases de formulário. "
        "Varie o começo da resposta: não comece respostas seguidas com a mesma palavra "
        "('Fechou', 'Beleza')."
    ),
    Registro.INFORMAL: (
        "Cliente escreve de modo informal: seja leve e próximo, mensagens curtas, "
        "sem formalidade excessiva. Escreva como numa conversa: 'pra', 'tá', 'beleza', "
        "'show'. Evite 'Olá', 'disponível', 'gostaria' e frases de formulário. "
        "Varie o começo da resposta: não comece respostas seguidas com a mesma palavra "
        "('Fechou', 'Beleza')."
    ),
    Registro.NEUTRO: "Cliente escreve de forma neutra: seja cordial e direto, sem gíria.",
}


def linha_de_registro(
    registro: Registro,
    *,
    tratamento: str | None,
    usa_emoji: bool,
    vocativo: VocativoDaResposta | None = None,
) -> str:
    """Instrucao curta e concreta do turno sobre como falar com este cliente."""
    if registro is Registro.FORMAL:
        if tratamento:
            base = (
                f"Cliente formal: trate por '{tratamento}' em todas as respostas, até o fim da "
                "conversa, sem gíria nem abreviação."
            )
        else:
            base = (
                "Cliente formal: linguagem cordial e correta, sem gíria nem abreviação. "
                "Se ele pediu um tratamento (ex.: 'o senhor') ou disse o nome, chame "
                "registrar_cliente."
            )
    else:
        base = _BASE_REGISTRO[registro]
        if tratamento:
            base += f" Trate o cliente por '{tratamento}' em todas as respostas."
        elif vocativo is not None and vocativo.palavra:
            base += f" Nesta resposta, chame-o de '{vocativo.palavra}' uma vez."
        elif vocativo is not None:
            base += (
                " Nesta resposta, não chame o cliente de nenhum apelido (irmão, mano, parceiro...)."
            )
    libera = usa_emoji and registro is not Registro.FORMAL
    emoji = (
        "O cliente usa emoji: um emoji pontual por mensagem, no máximo, quando combinar."
        if libera
        else "Não use emoji."
    )
    return f"{base} {emoji}"


# --- perfil comportamental ---------------------------------------------------------------------

_INSTRUCAO_PERFIL: dict[PerfilCliente, str] = {
    PerfilCliente.DIRETO: "Perfil direto: seja firme e objetivo, vá ao ponto e fale de prazo.",
    PerfilCliente.COMUNICATIVO: (
        "Perfil comunicativo: deixe-o falar, use o que ele contou, crie relação e faça-o "
        "imaginar o uso do aparelho."
    ),
    PerfilCliente.CAUTELOSO: (
        "Perfil cauteloso: dê mais informação e passe segurança (garantia, avaliação na loja, "
        "loja física)."
    ),
    PerfilCliente.DETALHISTA: (
        "Perfil detalhista: seja preciso, traga especificações e benefícios concretos, "
        "sem contrariá-lo."
    ),
}


def instrucao_perfil(perfil: PerfilCliente | None) -> str | None:
    return None if perfil is None else _INSTRUCAO_PERFIL.get(perfil)


class MotivoPerfilIgnorado(StrEnum):
    INDEFINIDO = "indefinido"
    CONFIANCA_BAIXA = "confianca_baixa"
    POUCAS_MENSAGENS = "poucas_mensagens"
    TROCA_ESGOTADA = "troca_esgotada"


@dataclass(frozen=True, slots=True)
class ResultadoPerfil:
    perfil: PerfilCliente | None
    trocas: int
    gravado: bool
    motivo: MotivoPerfilIgnorado | None = None


def aplicar_perfil(
    atual: PerfilCliente | None,
    trocas: int,
    mensagens_cliente: int,
    sugerido: PerfilCliente | None,
    confianca: float | None,
) -> ResultadoPerfil:
    """Decide se a sugestao do LLM vira o perfil do cliente.

    So grava com confianca >= `LIMITE_CONFIANCA` e depois de `MIN_MENSAGENS_PERFIL` mensagens do
    cliente; trocar um perfil ja gravado por outro so e possivel `MAX_TROCAS_PERFIL` vez.
    """

    def ignorar(motivo: MotivoPerfilIgnorado) -> ResultadoPerfil:
        return ResultadoPerfil(atual, trocas, False, motivo)

    if sugerido is None or sugerido is PerfilCliente.INDEFINIDO:
        return ignorar(MotivoPerfilIgnorado.INDEFINIDO)
    if confianca is None or confianca < LIMITE_CONFIANCA:
        return ignorar(MotivoPerfilIgnorado.CONFIANCA_BAIXA)
    if mensagens_cliente < MIN_MENSAGENS_PERFIL:
        return ignorar(MotivoPerfilIgnorado.POUCAS_MENSAGENS)
    if atual is None or atual is PerfilCliente.INDEFINIDO:
        return ResultadoPerfil(sugerido, trocas, True)
    if sugerido is atual:
        return ResultadoPerfil(atual, trocas, True)
    if trocas >= MAX_TROCAS_PERFIL:
        return ignorar(MotivoPerfilIgnorado.TROCA_ESGOTADA)
    return ResultadoPerfil(sugerido, trocas + 1, True)
