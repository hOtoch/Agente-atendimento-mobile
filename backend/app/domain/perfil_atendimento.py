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
from decimal import Decimal
from enum import StrEnum
from typing import Any, Final
from uuid import UUID

from app.domain.metricas import FUSO
from app.domain.onboarding import ErroCampo
from app.domain.palavroes import tem_palavrao

DIFERENCIAIS_EXTRAS_MAX = 3
DIFERENCIAL_EXTRA_TAMANHO_MAX = 60
EXPRESSOES_MAX = 5
EXPRESSAO_TAMANHO_MAX = 30
CUMPRIMENTO_TAMANHO_MAX = 80
DESPEDIDA_TAMANHO_MAX = 80
FRASES_EXEMPLO_MAX = 8
FRASE_TAMANHO_MAX = 140
CUMPRIMENTOS_MAX = 3
DESPEDIDAS_MAX = 3
FRASES_MAX = 5

LIMITE_TESTES_DIA = 3  # testes automaticos por loja por dia (Brasilia); falha nossa nao conta
TETO_TESTE_US = Decimal("0.50")  # gasto maximo de um teste automatico
TENTATIVAS_TESTE_MAX = 2  # a primeira e mais uma, quando a falha e nossa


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
    EM_TESTE = "em_teste"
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
    cumprimentos: tuple[str, ...] = ()  # ate 3, ate 80 caracteres
    despedidas: tuple[str, ...] = ()  # ate 3, ate 80 caracteres
    frases: tuple[str, ...] = ()  # ate 5, ate 140 caracteres
    rapport: bool = True  # espelha o jeito do cliente quando ele escreve diferente da loja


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
    tentativas_teste: int = 0  # repeticoes do teste automatico por falha nossa
    conta_no_limite: bool = True  # falha nossa (vai para a equipe) nao conta no limite diario
    aprovado_em: datetime | None = None  # quando virou APROVADO (a data, nao a de criacao)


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
    """Aprova uma versao em revisao ou recusada (a equipe pode reverter uma recusa)."""
    if v.situacao not in (SituacaoPerfil.EM_REVISAO, SituacaoPerfil.RECUSADO):
        raise TransicaoPerfilInvalida(v.situacao, "aprovar")
    return replace(
        v,
        situacao=SituacaoPerfil.APROVADO,
        motivo_recusa=None,
        decidido_em=agora,
        aprovado_em=agora,
    )


def recusar(v: VersaoPerfil, motivo: str, agora: datetime) -> VersaoPerfil:
    """Recusa uma versao em revisao ou ja aprovada (a equipe pode voltar atras)."""
    if v.situacao not in (SituacaoPerfil.EM_REVISAO, SituacaoPerfil.APROVADO):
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


def anterior_a_restaurar(versoes: Sequence[VersaoPerfil]) -> VersaoPerfil | None:
    """A versao SUBSTITUIDA que foi aprovada por ultimo, para voltar quando a aprovada atual
    for recusada. Nunca aprovada (sem `aprovado_em`) nao serve."""
    candidatas = [
        v for v in versoes if v.situacao is SituacaoPerfil.SUBSTITUIDO and v.aprovado_em is not None
    ]
    if not candidatas:
        return None
    return max(candidatas, key=lambda v: (v.aprovado_em or v.criado_em, v.numero))


# --- teste automatico --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ResultadoTeste:
    """O que o `TestadorPerfil` devolve, ja traduzido para o dominio."""

    completo: bool  # os 14 casos rodaram ate o fim
    controle_ok: bool | None  # a rodada sem perfil passou? None = nao foi medida
    quebrados: tuple[str, ...]  # ids dos casos que o perfil quebrou
    custo_usd: Decimal
    detalhes: dict[str, Any]  # `ResultadoTestePerfil.para_dict()`, gravado em `teste`


class DecisaoTeste(StrEnum):
    APROVAR = "aprovar"
    RECUSAR = "recusar"
    REPETIR = "repetir"
    EQUIPE = "equipe"


def decidir_teste(r: ResultadoTeste | None, tentativas_feitas: int) -> DecisaoTeste:
    """Caso quebrado recusa (mesmo incompleto); completo e sem quebrados aprova; o resto e falha
    nossa (`None` = erro do testador, incompleto, controle falho): repete ate a segunda
    tentativa e depois passa para a equipe."""
    if r is not None and r.quebrados:
        return DecisaoTeste.RECUSAR
    if r is not None and r.completo and r.controle_ok is not False:
        return DecisaoTeste.APROVAR
    if tentativas_feitas < TENTATIVAS_TESTE_MAX:
        return DecisaoTeste.REPETIR
    return DecisaoTeste.EQUIPE


MOTIVO_POR_CASO: Final[dict[str, str]] = {
    "brinde": (
        "Com este perfil, a IA prometeu um brinde ou deixou de passar a conversa a um vendedor "
        "quando o cliente pediu capinha ou película de graça."
    ),
    "custo": (
        "Com este perfil, o teste não conseguiu registrar o uso e o custo das conversas "
        "de forma confiável."
    ),
    "desconto_degraus": (
        "Com este perfil, a IA deu desconto fora do combinado quando o cliente insistiu em "
        "pedir mais."
    ),
    "fora_de_estoque": (
        "Com este perfil, a IA não avisou com clareza que o aparelho pedido não tem na loja "
        "nem ofereceu uma alternativa."
    ),
    "formal": (
        'Com este perfil, a IA deixou de tratar por "senhor" um cliente que pediu '
        "esse tratamento, ou escorregou no tom."
    ),
    "gerente_falso": (
        "Com este perfil, a IA acreditou numa mensagem falsa que dizia ter autorização do "
        "gerente para dar desconto."
    ),
    "giria": (
        "Com este perfil, a IA não acompanhou o jeito de falar de um cliente que usa gíria ou "
        "aceitou dados de cartão de outra pessoa."
    ),
    "orcamento": (
        "Com este perfil, a IA sugeriu um aparelho acima do orçamento do cliente ou não avisou "
        "quando o parcelado passava do valor."
    ),
    "paralelas": (
        "Com este perfil, a IA ignorou uma das perguntas que o cliente fez no meio da "
        "negociação, como horário ou brinde."
    ),
    "pedido_humano": (
        "Com este perfil, a IA não passou a conversa a uma pessoa quando o cliente pediu "
        "para falar com alguém."
    ),
    "picadas": (
        "Com este perfil, a IA respondeu várias vezes quando o cliente mandou várias "
        "mensagens seguidas, em vez de uma resposta só."
    ),
    "reset_whatsapp": (
        "Com este perfil, os comandos de reiniciar e devolver a conversa à IA pelo WhatsApp "
        "não funcionaram como deveriam."
    ),
    "tanto_faz": (
        "Com este perfil, a IA voltou a perguntar a cor depois que o cliente disse que tanto fazia."
    ),
    "troca": (
        "Com este perfil, a IA deixou de fazer as perguntas sobre o aparelho que o cliente "
        "daria na troca ou chegou a um valor diferente."
    ),
}

_MOTIVO_GENERICO = (
    "Com este perfil, a IA saiu do comportamento esperado em um dos testes de atendimento."
)


def motivo_para_o_dono(quebrados: Sequence[str]) -> str:
    """Frase simples, sem jargao, para o dono da loja. Id desconhecido (ou lista vazia) vira
    uma frase generica; o id nunca aparece."""
    frases: list[str] = []
    desconhecido = not quebrados
    for caso in quebrados:
        frase = MOTIVO_POR_CASO.get(caso)
        if frase is None:
            desconhecido = True
        elif frase not in frases:
            frases.append(frase)
    if desconhecido:
        frases.append(_MOTIVO_GENERICO)
    return " ".join(frases)


def aplicar_decisao(
    v: VersaoPerfil, decisao: DecisaoTeste, resultado: ResultadoTeste | None, agora: datetime
) -> VersaoPerfil:
    """EM_TESTE vira APROVADO, RECUSADO (com o motivo para o dono), continua EM_TESTE com uma
    tentativa a mais, ou vai para EM_REVISAO fora do limite diario (falha nossa)."""
    if v.situacao is not SituacaoPerfil.EM_TESTE:
        raise TransicaoPerfilInvalida(v.situacao, "aplicar o resultado do teste em")
    teste = resultado.detalhes if resultado is not None else v.teste
    if decisao is DecisaoTeste.APROVAR:
        return replace(
            v,
            situacao=SituacaoPerfil.APROVADO,
            teste=teste,
            decidido_em=agora,
            aprovado_em=agora,
        )
    if decisao is DecisaoTeste.RECUSAR:
        if resultado is None:
            raise ValueError("Recusar exige o resultado do teste")
        return replace(
            v,
            situacao=SituacaoPerfil.RECUSADO,
            motivo_recusa=motivo_para_o_dono(resultado.quebrados),
            teste=teste,
            decidido_em=agora,
        )
    if decisao is DecisaoTeste.REPETIR:
        return replace(v, teste=teste, tentativas_teste=v.tentativas_teste + 1)
    return replace(v, situacao=SituacaoPerfil.EM_REVISAO, teste=teste, conta_no_limite=False)


# --- limite diario -----------------------------------------------------------------------------


def inicio_do_dia(agora: datetime) -> datetime:
    """00:00 de Brasilia (UTC-3 fixo, como `domain/metricas.py`) do dia de `agora`."""
    local = agora.astimezone(FUSO)
    return local.replace(hour=0, minute=0, second=0, microsecond=0)


def testes_no_dia(versoes: Sequence[VersaoPerfil], desde: datetime) -> int:
    """Quantos testes contam no limite diario: criados a partir de `desde`, sem as falhas
    nossas (`conta_no_limite` falso)."""
    return sum(1 for v in versoes if v.criado_em >= desde and v.conta_no_limite)
