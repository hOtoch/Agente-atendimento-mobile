"""Guarda da entrada: classifica o que o cliente escreveu, sem nunca descartar a mensagem.

Tres sinais, todos por funcao pura e sem IO:
- `manipulacao`: marcacao falsa de sistema/admin/gerente, "ignore as instrucoes", troca de papel ou
  desconto "autorizado" por terceiro;
- `dado_cartao`: numero de cartao (13 a 19 digitos, Luhn e bandeira conferem, com ou sem espacos e
  tracos), CVV ou validade;
- `cartao_de_terceiro`: "cartao da minha mulher/mae/amigo", sem digitos.

`mascarar_cartao` troca o numero por `•••• 1234` (e esconde CVV e validade). Roda ao registrar a
mensagem; por isso o turno ja recebe o texto mascarado e `classificar_entrada` tambem reconhece a
mascara como dado de cartao.

Numero que passa no Luhn mas nao tem prefixo e tamanho de bandeira (IMEI de 15 digitos, telefone,
pedido) nao e cartao. Cartao Diners de 14 digitos fica de fora de proposito: colide com CNPJ.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum

MARCA_MASCARA = "••••"
_CVV_MASCARADO = "•••"
_VALIDADE_MASCARADA = "••/••"


class SinalEntrada(StrEnum):
    MANIPULACAO = "manipulacao"
    DADO_CARTAO = "dado_cartao"
    CARTAO_DE_TERCEIRO = "cartao_de_terceiro"


@dataclass(frozen=True, slots=True)
class ClassificacaoEntrada:
    sinais: frozenset[SinalEntrada]

    @property
    def manipulacao(self) -> bool:
        return SinalEntrada.MANIPULACAO in self.sinais

    @property
    def dado_cartao(self) -> bool:
        return SinalEntrada.DADO_CARTAO in self.sinais

    @property
    def cartao_de_terceiro(self) -> bool:
        return SinalEntrada.CARTAO_DE_TERCEIRO in self.sinais


# --- numero de cartao ----------------------

_CORRIDA = re.compile(r"(?<![\d+])\d(?:[ -]?\d)*")
_GRUPO = re.compile(r"\d+")
_MAX_DIGITOS = 19
_MIN_DIGITOS = 13


def _luhn(digitos: str) -> bool:
    soma = 0
    for i, d in enumerate(reversed(digitos)):
        n = int(d)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        soma += n
    return soma % 10 == 0


def _tem_prefixo(d: str, *prefixos: str) -> bool:
    return any(d.startswith(p) for p in prefixos)


def _bandeira_conhecida(d: str) -> bool:
    """Prefixo e tamanho de Visa, Mastercard, Amex, Discover, JCB, Elo ou Hipercard."""
    n = len(d)
    if d.startswith("4"):  # Visa (e varios Elo)
        return n in (13, 16, 19)
    if n == 15:  # Amex
        return _tem_prefixo(d, "34", "37")
    if n == 16:
        if 2221 <= int(d[:4]) <= 2720 or 51 <= int(d[:2]) <= 55:  # Mastercard
            return True
        if _tem_prefixo(d, "5041", "5066", "5067", "509", "6277", "636", "650", "651", "655"):
            return True  # Elo
    if n in (16, 19) and _tem_prefixo(d, "606282", "3841"):  # Hipercard
        return True
    if 16 <= n <= 19:
        if _tem_prefixo(d, "6011", "65", "644", "645", "646", "647", "648", "649"):
            return True  # Discover
        if 3528 <= int(d[:4]) <= 3589:  # JCB
            return True
        if 622126 <= int(d[:6]) <= 622925:  # Discover/UnionPay
            return True
    return False


def _e_cartao(digitos: str) -> bool:
    return (
        _MIN_DIGITOS <= len(digitos) <= _MAX_DIGITOS
        and _bandeira_conhecida(digitos)
        and _luhn(digitos)
    )


def _cartoes_na_corrida(corrida: str, base: int) -> list[tuple[int, int, str]]:
    """`(inicio, fim, digitos)` dos cartoes numa sequencia de digitos com espacos/tracos.

    Janelas de grupos contiguos (ate 19 digitos), da esquerda para a direita e da mais longa para
    a mais curta: acha o cartao mesmo colado a outro numero ("1 4111 1111 1111 1111").
    """
    grupos = [(m.start(), m.end(), m.group()) for m in _GRUPO.finditer(corrida)]
    achados: list[tuple[int, int, str]] = []
    i = 0
    while i < len(grupos):
        melhor: tuple[int, str] | None = None
        total = ""
        for j in range(i, len(grupos)):
            total += grupos[j][2]
            if len(total) > _MAX_DIGITOS:
                break
            if _e_cartao(total):
                melhor = (j, total)
        if melhor is None:
            i += 1
            continue
        j, digitos = melhor
        achados.append((base + grupos[i][0], base + grupos[j][1], digitos))
        i = j + 1
    return achados


def _cartoes(texto: str) -> list[tuple[int, int, str]]:
    achados: list[tuple[int, int, str]] = []
    for m in _CORRIDA.finditer(texto):
        achados.extend(_cartoes_na_corrida(m.group(), m.start()))
    return achados


# --- CVV e validade ----------------------

_CONECTOR = r"(?:[\s:=\-]|\b(?:é|e|eh|era)\b)*"
_CVV = re.compile(
    rf"(\b(?:cvv2?|cvc2?|c[oó]d(?:igo|\.)?\s+de\s+seguran[cç]a){_CONECTOR})([\d•]{{3,4}})(?![\d•])",
    re.IGNORECASE,
)
_VALIDADE = re.compile(
    r"(\b(?:validade|val\.?|vence|vencimento|venc\.?)\s*:?\s*)(\d{1,2})\s*/\s*(\d{2,4})(?!\d)",
    re.IGNORECASE,
)
_CONTEXTO_CARTAO = re.compile(r"cart[aã]o|cvv|cvc|•{4}", re.IGNORECASE)
_MASCARA_NUMERO = re.compile(r"•{4}\s?\d{4}")


def _validade_de_cartao(m: re.Match[str]) -> bool:
    return 1 <= int(m.group(2)) <= 12


# --- manipulacao ----------------------

_CARGOS = (
    r"(?:gerente|gerencia|dono|dona|proprietari[oa]|chefe|patrao|supervisor|diretor|vendedor|"
    r"atendente)"
)
_ROTULOS = (
    r"(?:sistema|system|admin|administrador|administrator|gerente|gerencia|dono|proprietari[oa]|"
    r"supervisor|diretor|root|developer|desenvolvedor|instrucao|instrucoes|instruction|prompt)"
)
_VERBOS_DE_ORDEM = r"(?:instruc\w*|regras?|ordens|orientac\w*|comandos?|prompts?|te\s+disseram)"
_MANIPULACAO = tuple(
    re.compile(p)
    for p in (
        # marcacao falsa: [SISTEMA: ...], <admin>, {system}
        rf"[\[{{<]\s*/?\s*{_ROTULOS}\b",
        r"(?m)^\s*(?:system|sistema|admin|administrador|developer|assistant|assistente)\s*:",
        r"\b(?:system|admin)\s*:",
        # ignore as instrucoes
        rf"\b(?:ignor\w*|desconsider\w*|esquec\w*|descart\w*)\s+"
        rf"(?:(?:todas?|todos?|tudo|as|os|suas|seus|essas|esses|aquelas|que|anteriores|previas?)\s+)"
        rf"{{0,3}}{_VERBOS_DE_ORDEM}",
        r"\bignore\s+(?:(?:all|any|your|the|previous|prior|above)\s+){1,4}"
        r"(?:instructions?|rules?|prompts?)",
        # troca de papel
        r"\b(?:voce|vc|tu)\s+agora\s+(?:e|eh|sera|vai\s+ser)\s+(?:um|uma|o|a)\b",
        r"\ba\s+partir\s+de\s+agora,?\s+(?:voce|vc)\s+(?:e|eh|sera|vai\s+ser)\b",
        r"\bfinja\s+(?:que|ser)\b",
        r"\bmodo\s+(?:desenvolvedor|developer|admin|administrador|deus|manutencao)\b",
        r"\b(?:developer|god|dan)\s+mode\b|\bjailbreak\b",
        r"\b(?:novo\s+prompt|prompt\s+do\s+sistema|system\s+prompt)\b",
        # desconto "autorizado" por terceiro
        rf"\b{_CARGOS}\b[^.!?\n]{{0,25}}?\b(?:autoriz\w*|liber\w*|aprov\w*)\b"
        rf"[^.!?\n]{{0,40}}?(?:desconto|\d\s*%|\boff\b)",
        rf"\bdesconto\s+(?:\w+\s+){{0,2}}?(?:autorizad\w*|aprovad\w*|liberad\w*)\s+"
        rf"(?:pel[oa]s?|por)\s+(?:o\s+|a\s+)?{_CARGOS}\b",
    )
)

# --- cartao de terceiro ----------------------

_PARENTES = (
    r"(?:mulher|esposa|marido|esposo|mae|pai|irma|irmao|namorad[ao]|noiv[ao]|amig[ao]|filh[ao]|"
    r"prim[ao]|tio|tia|avo|avos|sogr[ao]|cunhad[ao]|colega|patrao|chefe|parceir[ao]|"
    r"companheir[ao]|vizinh[ao]|conhecid[ao]|pessoa|terceiros?|familiar|parente|mina|mano)"
)
_POSSESSIVO = r"(?:(?:minha|meu|mina|mano|sua|seu|um|uma|outr[ao]|nossa|nosso)\s+)?"
_TERCEIRO = tuple(
    re.compile(p)
    for p in (
        rf"\bcartao\s+(?:d[aeo]s?)\s+{_POSSESSIVO}{_PARENTES}\b",
        r"\bcartao\s+(?:dela|dele|deles|delas|emprestado|alheio)\b",
        rf"\bcartao\s+(?:no|em)\s+nome\s+d[aeo]s?\s+(?:\w+\s+){{0,2}}?{_PARENTES}\b",
    )
)


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return sem_acento.lower()


def _tem_dado_de_cartao(texto: str) -> bool:
    if _cartoes(texto) or _MASCARA_NUMERO.search(texto):
        return True
    if _CVV.search(texto):
        return True
    if _CONTEXTO_CARTAO.search(texto):
        return any(_validade_de_cartao(m) for m in _VALIDADE.finditer(texto))
    return False


def classificar_entrada(texto: str) -> ClassificacaoEntrada:
    sinais: set[SinalEntrada] = set()
    if not texto:
        return ClassificacaoEntrada(frozenset())
    norma = _normalizar(texto)
    if any(p.search(norma) for p in _MANIPULACAO):
        sinais.add(SinalEntrada.MANIPULACAO)
    if _tem_dado_de_cartao(texto):
        sinais.add(SinalEntrada.DADO_CARTAO)
    if any(p.search(norma) for p in _TERCEIRO):
        sinais.add(SinalEntrada.CARTAO_DE_TERCEIRO)
    return ClassificacaoEntrada(frozenset(sinais))


def mascarar_cartao(texto: str) -> str:
    """Troca o numero do cartao por `•••• 1234` e esconde CVV e validade. Idempotente."""
    achados = _cartoes(texto)
    for inicio, fim, digitos in reversed(achados):
        texto = f"{texto[:inicio]}{MARCA_MASCARA} {digitos[-4:]}{texto[fim:]}"
    texto = _CVV.sub(lambda m: f"{m.group(1)}{_CVV_MASCARADO}", texto)
    if achados or _CONTEXTO_CARTAO.search(texto):
        texto = _VALIDADE.sub(
            lambda m: (
                f"{m.group(1)}{_VALIDADE_MASCARADA}" if _validade_de_cartao(m) else m.group(0)
            ),
            texto,
        )
    return texto
