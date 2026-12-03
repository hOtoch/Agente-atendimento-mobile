"""Perfil de atendimento da loja: a voz da loja por cima do metodo da Power.

O perfil so ajusta o estilo (tom de partida, emojis, ritmo, diferenciais, expressoes,
cumprimento e despedida); nunca mexe em regra de negocio. Regras deste modulo:

- as respostas do questionario vencem o que foi observado nas conversas;
- frase ou expressao com valor, numero, promocao ou nome de cliente nunca entra;
- vale sempre a ultima versao APROVADA, e so se o perfil da loja estiver ativo.

Dominio puro: sem IO e sem imports do projeto fora de `domain`.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from app.domain.onboarding import ErroCampo

DIFERENCIAIS_EXTRAS_MAX = 3
DIFERENCIAL_EXTRA_TAMANHO_MAX = 60
EXPRESSOES_MAX = 5
EXPRESSAO_TAMANHO_MAX = 30
CUMPRIMENTO_TAMANHO_MAX = 80
DESPEDIDA_TAMANHO_MAX = 80
FRASES_EXEMPLO_MAX = 8
FRASE_TAMANHO_MAX = 140


class TomPartida(StrEnum):
    FORMAL = "formal"
    NEUTRO = "neutro"
    DESCONTRAIDO = "descontraido"


class UsoEmoji(StrEnum):
    NENHUM = "nenhum"
    POUCOS = "poucos"
    BASTANTE = "bastante"


class Ritmo(StrEnum):
    DIRETO = "direto"
    CONSULTIVO = "consultivo"


class Diferencial(StrEnum):
    GARANTIA_PROPRIA = "garantia_propria"
    ASSISTENCIA_PROPRIA = "assistencia_propria"
    ENTREGA_MESMO_DIA = "entrega_mesmo_dia"
    APARELHOS_REVISADOS = "aparelhos_revisados"


class SituacaoPerfil(StrEnum):
    EM_LEITURA = "em_leitura"
    FALHA_LEITURA = "falha_leitura"
    EM_REVISAO = "em_revisao"
    APROVADO = "aprovado"
    RECUSADO = "recusado"
    SUBSTITUIDO = "substituido"


# Conversas anonimizadas guardadas na versao ate a leitura terminar: cada conversa e uma
# sequencia de mensagens (autor, texto), com autor "loja" ou "cliente".
ConversasAnonimizadas = tuple[tuple[tuple[str, str], ...], ...]


@dataclass(frozen=True, slots=True)
class RespostasAtendimento:
    tom: TomPartida
    emoji: UsoEmoji
    ritmo: Ritmo
    diferenciais: frozenset[Diferencial]
    diferenciais_extras: tuple[str, ...] = ()  # ate 3, ate 60 caracteres, sem R$ nem promocao
    expressoes: tuple[str, ...] = ()  # ate 5, ate 30 caracteres


@dataclass(frozen=True, slots=True)
class VozExtraida:
    cumprimento: str | None = None  # ate 80
    despedida: str | None = None  # ate 80
    expressoes: tuple[str, ...] = ()
    frases_exemplo: tuple[str, ...] = ()  # 0 a 8, ate 140, ja filtradas
    tom_observado: TomPartida | None = None  # so para divergencias
    emoji_observado: UsoEmoji | None = None


@dataclass(frozen=True, slots=True)
class PerfilAtendimento:
    respostas: RespostasAtendimento
    voz: VozExtraida = VozExtraida()
    # expressoes efetivas = respostas.expressoes + voz.expressoes, sem repetir, ate 5


@dataclass(frozen=True, slots=True)
class VersaoPerfil:
    id: UUID
    loja_id: UUID
    numero: int
    situacao: SituacaoPerfil
    respostas: RespostasAtendimento
    voz: VozExtraida | None  # None ate a leitura terminar
    divergencias: tuple[str, ...]
    conversas: ConversasAnonimizadas | None  # None depois da leitura (ou sem conversas)
    motivo_recusa: str | None
    teste: dict[str, Any] | None  # resultado do `--testar` da equipe
    criado_em: datetime
    decidido_em: datetime | None


@dataclass(frozen=True, slots=True)
class NovaVersao:
    """O que o caso de uso passa para `criar_versao`: o repositorio numera e carimba."""

    situacao: SituacaoPerfil
    respostas: RespostasAtendimento
    voz: VozExtraida | None = None
    divergencias: tuple[str, ...] = ()
    conversas: ConversasAnonimizadas | None = None


class TransicaoPerfilInvalida(Exception):
    """A versao nao esta na situacao que a operacao exige."""

    def __init__(self, atual: SituacaoPerfil, acao: str) -> None:
        super().__init__(f"Nao da para {acao} uma versao {atual.value}")
        self.atual = atual
        self.acao = acao


# --- filtros -----------------------------------------------------------------------------------


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in sem_acento if not unicodedata.combining(c)).casefold()


_PROMOCAO = re.compile(
    r"\b(?:gratis|gratuit\w*|desconto\w*|promoc\w*|promo|brinde\w*|oferta\w*"
    r"|so hoje|ultimas? unidades?)\b"
)


def _tem_valor_ou_promocao(norm: str) -> bool:
    return "r$" in norm or _PROMOCAO.search(norm) is not None


def _tem_nome(norm: str, nomes: Iterable[str]) -> bool:
    for nome in nomes:
        n = _normalizar(nome).strip()
        if len(n) >= 2 and re.search(rf"\b{re.escape(n)}\b", norm):
            return True
    return False


def _aceitavel(texto: str, limite: int, nomes: Iterable[str]) -> bool:
    limpo = texto.strip()
    if not limpo or len(limpo) > limite:
        return False
    norm = _normalizar(limpo)
    if any(c.isdigit() for c in norm) or _tem_valor_ou_promocao(norm):
        return False
    return not _tem_nome(norm, nomes)


def frase_aceitavel(frase: str, nomes_proibidos: Iterable[str] = ()) -> bool:
    """Recusa digito, 'R$', palavra de promocao (gratis, desconto, promocao, brinde, so hoje,
    ultimas unidades, oferta), nome proibido e frase vazia ou acima de 140 caracteres."""
    return _aceitavel(frase, FRASE_TAMANHO_MAX, nomes_proibidos)


def expressao_aceitavel(expressao: str, nomes_proibidos: Iterable[str] = ()) -> bool:
    """Mesmos filtros da frase, com o limite de 30 caracteres da expressao."""
    return _aceitavel(expressao, EXPRESSAO_TAMANHO_MAX, nomes_proibidos)


# --- validacao ---------------------------------------------------------------------------------


def validar_respostas(r: RespostasAtendimento) -> list[ErroCampo]:
    """Limites do questionario. As escolhas (enums) ja chegam tipadas."""
    erros: list[ErroCampo] = []
    extras = [e.strip() for e in r.diferenciais_extras]
    if len(extras) > DIFERENCIAIS_EXTRAS_MAX:
        erros.append(
            ErroCampo("diferenciais_extras", f"Use no máximo {DIFERENCIAIS_EXTRAS_MAX} itens")
        )
    for extra in extras:
        if not extra:
            erros.append(ErroCampo("diferenciais_extras", "Não deixe item em branco"))
        elif len(extra) > DIFERENCIAL_EXTRA_TAMANHO_MAX:
            erros.append(
                ErroCampo(
                    "diferenciais_extras",
                    f"Cada item pode ter no máximo {DIFERENCIAL_EXTRA_TAMANHO_MAX} caracteres",
                )
            )
        elif _tem_valor_ou_promocao(_normalizar(extra)):
            erros.append(
                ErroCampo("diferenciais_extras", "Não use valores nem promoções neste campo")
            )
    expressoes = [e.strip() for e in r.expressoes]
    if len(expressoes) > EXPRESSOES_MAX:
        erros.append(ErroCampo("expressoes", f"Use no máximo {EXPRESSOES_MAX} expressões"))
    for expressao in expressoes:
        if not expressao:
            erros.append(ErroCampo("expressoes", "Não deixe expressão em branco"))
        elif len(expressao) > EXPRESSAO_TAMANHO_MAX:
            erros.append(
                ErroCampo(
                    "expressoes",
                    f"Cada expressão pode ter no máximo {EXPRESSAO_TAMANHO_MAX} caracteres",
                )
            )
        elif not expressao_aceitavel(expressao):
            erros.append(
                ErroCampo("expressoes", "Não use números, valores nem palavras de promoção")
            )
    return erros


# --- combinacao --------------------------------------------------------------------------------

_ROTULO_TOM = {
    TomPartida.FORMAL: "formal",
    TomPartida.NEUTRO: "neutro",
    TomPartida.DESCONTRAIDO: "descontraído",
}


def _sem_repetir(itens: Iterable[str], inicial: Iterable[str] = ()) -> list[str]:
    vistos = {_normalizar(i).strip() for i in inicial}
    saida: list[str] = []
    for item in itens:
        limpo = item.strip()
        chave = _normalizar(limpo)
        if chave not in vistos:
            vistos.add(chave)
            saida.append(limpo)
    return saida


def _curto_aceitavel(texto: str | None, limite: int, nomes: Sequence[str]) -> str | None:
    if texto is None:
        return None
    limpo = texto.strip()
    return limpo if _aceitavel(limpo, limite, nomes) else None


def combinar(
    r: RespostasAtendimento, extraida: VozExtraida, nomes: Iterable[str]
) -> PerfilAtendimento:
    """As respostas vencem; frases e expressoes passam pelos filtros; expressoes ate 5."""
    proibidos = tuple(nomes)
    expressoes = _sem_repetir(e for e in extraida.expressoes if expressao_aceitavel(e, proibidos))[
        :EXPRESSOES_MAX
    ]
    frases = _sem_repetir(f for f in extraida.frases_exemplo if frase_aceitavel(f, proibidos))
    voz = VozExtraida(
        cumprimento=_curto_aceitavel(extraida.cumprimento, CUMPRIMENTO_TAMANHO_MAX, proibidos),
        despedida=_curto_aceitavel(extraida.despedida, DESPEDIDA_TAMANHO_MAX, proibidos),
        expressoes=tuple(expressoes),
        frases_exemplo=tuple(frases[:FRASES_EXEMPLO_MAX]),
        tom_observado=extraida.tom_observado,
        emoji_observado=extraida.emoji_observado,
    )
    return PerfilAtendimento(respostas=r, voz=voz)


def expressoes_efetivas(perfil: PerfilAtendimento) -> tuple[str, ...]:
    """As do questionario primeiro, depois as da extracao; sem repetir, ate 5."""
    todas = _sem_repetir((*perfil.respostas.expressoes, *perfil.voz.expressoes))
    return tuple(todas[:EXPRESSOES_MAX])


def divergencias(r: RespostasAtendimento, extraida: VozExtraida) -> tuple[str, ...]:
    """Onde as conversas contradizem o questionario (a equipe ve; o questionario vale)."""
    achados: list[str] = []
    if extraida.tom_observado is not None and extraida.tom_observado is not r.tom:
        achados.append(
            f"Tom: o questionário diz {_ROTULO_TOM[r.tom]}, "
            f"mas as conversas parecem {_ROTULO_TOM[extraida.tom_observado]}"
        )
    if extraida.emoji_observado is not None and extraida.emoji_observado is not r.emoji:
        achados.append(
            f"Emojis: o questionário diz {r.emoji.value}, "
            f"mas as conversas usam {extraida.emoji_observado.value}"
        )
    return tuple(achados)


# --- transicoes --------------------------------------------------------------------------------


def concluir_leitura(
    v: VersaoPerfil, voz: VozExtraida, divergencias_: tuple[str, ...]
) -> VersaoPerfil:
    """Fim da leitura: vai para revisao e as conversas anonimizadas sao apagadas."""
    if v.situacao is not SituacaoPerfil.EM_LEITURA:
        raise TransicaoPerfilInvalida(v.situacao, "concluir a leitura de")
    return replace(
        v,
        situacao=SituacaoPerfil.EM_REVISAO,
        voz=voz,
        divergencias=divergencias_,
        conversas=None,
    )


def falhar_leitura(v: VersaoPerfil) -> VersaoPerfil:
    """A leitura falhou: as conversas anonimizadas tambem sao apagadas."""
    if v.situacao is not SituacaoPerfil.EM_LEITURA:
        raise TransicaoPerfilInvalida(v.situacao, "falhar a leitura de")
    return replace(v, situacao=SituacaoPerfil.FALHA_LEITURA, conversas=None)


def aprovar(v: VersaoPerfil, agora: datetime) -> VersaoPerfil:
    if v.situacao is not SituacaoPerfil.EM_REVISAO:
        raise TransicaoPerfilInvalida(v.situacao, "aprovar")
    return replace(v, situacao=SituacaoPerfil.APROVADO, decidido_em=agora)


def recusar(v: VersaoPerfil, motivo: str, agora: datetime) -> VersaoPerfil:
    if v.situacao is not SituacaoPerfil.EM_REVISAO:
        raise TransicaoPerfilInvalida(v.situacao, "recusar")
    motivo_limpo = motivo.strip()
    if not motivo_limpo:
        raise ValueError("O motivo da recusa é obrigatório")
    return replace(
        v, situacao=SituacaoPerfil.RECUSADO, motivo_recusa=motivo_limpo, decidido_em=agora
    )


def substituir(v: VersaoPerfil) -> VersaoPerfil:
    """Uma versao mais nova toma o lugar desta. Recusada e substituida ficam como estao."""
    if v.situacao in (SituacaoPerfil.RECUSADO, SituacaoPerfil.SUBSTITUIDO):
        raise TransicaoPerfilInvalida(v.situacao, "substituir")
    return replace(v, situacao=SituacaoPerfil.SUBSTITUIDO, conversas=None)


def perfil_vigente(versoes: Sequence[VersaoPerfil], ativo: bool) -> PerfilAtendimento | None:
    """A versao APROVADO mais recente, se `ativo`; senao None (vale o padrao)."""
    if not ativo:
        return None
    aprovadas = [v for v in versoes if v.situacao is SituacaoPerfil.APROVADO]
    if not aprovadas:
        return None
    mais_recente = max(aprovadas, key=lambda v: v.numero)
    return PerfilAtendimento(
        respostas=mais_recente.respostas, voz=mais_recente.voz or VozExtraida()
    )
