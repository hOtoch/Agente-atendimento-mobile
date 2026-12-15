"""Perfil de atendimento da loja: a voz da loja por cima do metodo da Power.

O perfil so ajusta o estilo (tom de partida, emojis, ritmo, diferenciais, expressoes,
cumprimentos, despedidas, frases e rapport); nunca mexe em regra de negocio. Regras deste modulo:

- a voz vem so do formulario preenchido pelo dono (nada e lido de conversas);
- frase ou expressao com valor, numero, promocao ou palavrao nunca entra;
- o envio vale na hora (nao ha mais teste): vale sempre a ultima versao APROVADA, e so se o
  perfil da loja estiver ativo. A equipe so pode derrubar a versao em uso.
- o envio exige o aceite do dono (`TEXTO_ACEITE`): o que ele escreveu e responsabilidade da loja.

Dominio puro: sem IO e sem imports do projeto fora de `domain`.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from app.domain.onboarding import ErroCampo
from app.domain.palavroes import tem_palavrao

DIFERENCIAIS_EXTRAS_MAX = 3
DIFERENCIAL_EXTRA_TAMANHO_MAX = 60
EXPRESSOES_MAX = 5
EXPRESSAO_TAMANHO_MAX = 30
CUMPRIMENTO_TAMANHO_MAX = 80
DESPEDIDA_TAMANHO_MAX = 80
FRASE_TAMANHO_MAX = 140
CUMPRIMENTOS_MAX = 3
DESPEDIDAS_MAX = 3
FRASES_MAX = 5

TEXTO_ACEITE = (
    "Entendo que as frases e expressões que escrevi serão usadas pela IA com os meus clientes "
    "como estão, e que elas são responsabilidade da loja."
)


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


class AceiteAusente(Exception):
    """O dono enviou o formulario sem marcar o aceite (422, caminho `aceite`)."""

    def __init__(self) -> None:
        super().__init__("Marque o aceite para enviar.")


def exigir_aceite(aceite: bool) -> None:
    """O envio so vale com o aceite marcado: levanta `AceiteAusente` se nao estiver."""
    if not aceite:
        raise AceiteAusente


class SituacaoPerfil(StrEnum):
    APROVADO = "aprovado"
    RECUSADO = "recusado"
    SUBSTITUIDO = "substituido"


@dataclass(frozen=True, slots=True)
class RespostasAtendimento:
    tom: TomPartida
    emoji: UsoEmoji
    ritmo: Ritmo
    diferenciais: frozenset[Diferencial]
    diferenciais_extras: tuple[str, ...] = ()  # ate 3, ate 60 caracteres, sem R$ nem promocao
    expressoes: tuple[str, ...] = ()  # ate 5, ate 30 caracteres
    cumprimentos: tuple[str, ...] = ()  # ate 3, ate 80 caracteres
    despedidas: tuple[str, ...] = ()  # ate 3, ate 80 caracteres
    frases: tuple[str, ...] = ()  # ate 5, ate 140 caracteres
    rapport: bool = True  # espelha o jeito do cliente quando ele escreve diferente da loja


@dataclass(frozen=True, slots=True)
class PerfilAtendimento:
    respostas: RespostasAtendimento
    versao_id: UUID | None = None  # preenchido pelo leitor (prova da versao); fora do formulario


@dataclass(frozen=True, slots=True)
class VersaoPerfil:
    id: UUID
    loja_id: UUID
    numero: int
    situacao: SituacaoPerfil
    respostas: RespostasAtendimento
    motivo_recusa: str | None
    criado_em: datetime
    decidido_em: datetime | None
    aprovado_em: datetime | None = None  # quando virou APROVADO (a data, nao a de criacao)
    # Quem enviou e o aceite que o dono deu. None nas versoes anteriores a spec 045.
    enviado_por: UUID | None = None
    aceite_em: datetime | None = None
    aceite_texto: str | None = None  # o texto que valia no envio (pode mudar com o tempo)
    enviado_por_email: str | None = None  # so leitura: o repositorio preenche; `salvar` ignora


@dataclass(frozen=True, slots=True)
class NovaVersao:
    """O que o caso de uso passa para `criar_versao`: o repositorio numera e carimba.

    Nasce `aprovado` (o envio vale na hora); `aprovado_em` carimba a data em que passou a valer.
    """

    respostas: RespostasAtendimento
    enviado_por: UUID | None = None
    aceite_em: datetime | None = None
    aceite_texto: str | None = None
    situacao: SituacaoPerfil = SituacaoPerfil.APROVADO
    aprovado_em: datetime | None = None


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


_MSG_PALAVRAO = "Não use palavrão nem ofensa"


def _validar_textos(
    campo: str, textos: Sequence[str], maximo: int, tamanho: int
) -> list[ErroCampo]:
    """Lista de textos livres: quantidade (repetido conta uma vez), vazio, tamanho, digito,
    valor, promocao e palavrao. O erro de item leva o indice no caminho (`frases.2`)."""
    erros: list[ErroCampo] = []
    distintos = {_normalizar(t).strip() for t in textos if t.strip()}
    if len(distintos) > maximo:
        erros.append(ErroCampo(campo, f"Use no máximo {maximo} itens"))
    for i, bruto in enumerate(textos):
        texto = bruto.strip()
        caminho = f"{campo}.{i}"
        norm = _normalizar(texto)
        if not texto:
            erros.append(ErroCampo(caminho, "Não deixe item em branco"))
        elif len(texto) > tamanho:
            erros.append(ErroCampo(caminho, f"Use no máximo {tamanho} caracteres"))
        elif any(c.isdigit() for c in norm) or _tem_valor_ou_promocao(norm):
            erros.append(ErroCampo(caminho, "Não use números, valores nem palavras de promoção"))
        elif tem_palavrao(texto):
            erros.append(ErroCampo(caminho, _MSG_PALAVRAO))
    return erros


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
        elif tem_palavrao(extra):
            erros.append(ErroCampo("diferenciais_extras", _MSG_PALAVRAO))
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
        elif tem_palavrao(expressao):
            erros.append(ErroCampo("expressoes", _MSG_PALAVRAO))
    erros += _validar_textos(
        "cumprimentos", r.cumprimentos, CUMPRIMENTOS_MAX, CUMPRIMENTO_TAMANHO_MAX
    )
    erros += _validar_textos("despedidas", r.despedidas, DESPEDIDAS_MAX, DESPEDIDA_TAMANHO_MAX)
    erros += _validar_textos("frases", r.frases, FRASES_MAX, FRASE_TAMANHO_MAX)
    return erros


def sem_repetidos(r: RespostasAtendimento) -> RespostasAtendimento:
    """Tira o texto repetido (sem diferenca de maiuscula, acento ou espaco nas pontas), dentro de
    um campo e entre campos: fica a primeira ocorrencia, na ordem do formulario. E o que se grava,
    entao a versao e o prompt nunca trazem o mesmo texto duas vezes nem mais itens que o limite
    (a validacao conta os distintos de cada campo)."""
    vistos: set[str] = set()

    def novos(textos: Sequence[str]) -> tuple[str, ...]:
        ficam: list[str] = []
        for bruto in textos:
            chave = _normalizar(bruto).strip()
            if chave not in vistos:
                vistos.add(chave)
                ficam.append(bruto.strip())
        return tuple(ficam)

    # a ordem das chamadas e a do formulario: quem aparece primeiro fica
    diferenciais_extras = novos(r.diferenciais_extras)
    expressoes = novos(r.expressoes)
    cumprimentos = novos(r.cumprimentos)
    despedidas = novos(r.despedidas)
    frases = novos(r.frases)
    return replace(
        r,
        diferenciais_extras=diferenciais_extras,
        expressoes=expressoes,
        cumprimentos=cumprimentos,
        despedidas=despedidas,
        frases=frases,
    )


# --- transicoes --------------------------------------------------------------------------------


def recusar(v: VersaoPerfil, motivo: str, agora: datetime) -> VersaoPerfil:
    """Derruba a versao aprovada em uso (so a equipe, com motivo)."""
    if v.situacao is not SituacaoPerfil.APROVADO:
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
    return replace(v, situacao=SituacaoPerfil.SUBSTITUIDO)


def perfil_vigente(versoes: Sequence[VersaoPerfil], ativo: bool) -> PerfilAtendimento | None:
    """A versao APROVADO mais recente, se `ativo`; senao None (vale o padrao). O perfil leva o
    `versao_id`: a mensagem da IA grava dele qual versao valia."""
    if not ativo:
        return None
    aprovadas = [v for v in versoes if v.situacao is SituacaoPerfil.APROVADO]
    if not aprovadas:
        return None
    mais_recente = max(aprovadas, key=lambda v: v.numero)
    return PerfilAtendimento(respostas=mais_recente.respostas, versao_id=mais_recente.id)


def anterior_a_restaurar(versoes: Sequence[VersaoPerfil]) -> VersaoPerfil | None:
    """A versao SUBSTITUIDA que foi aprovada por ultimo, para voltar quando a aprovada atual
    for derrubada. Nunca aprovada (sem `aprovado_em`) nao serve."""
    candidatas = [
        v for v in versoes if v.situacao is SituacaoPerfil.SUBSTITUIDO and v.aprovado_em is not None
    ]
    if not candidatas:
        return None
    return max(candidatas, key=lambda v: (v.aprovado_em or v.criado_em, v.numero))
