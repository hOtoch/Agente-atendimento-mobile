"""Evidencia de que o cliente informou um campo da ficha (regras puras sobre texto, sem IO).

O LLM le a fala e chama a ferramenta com o valor; o codigo so grava se houver prova de que o
cliente falou do assunto: ele o citou na mensagem (`fala_cita`) ou a IA acabou de perguntar sobre
ele (`assuntos_perguntados` da ultima resposta). Sem prova, o campo continua nulo e vira pergunta.
"""

from __future__ import annotations

import re
import unicodedata
from enum import StrEnum


class Assunto(StrEnum):
    TROCA = "troca"
    DATA = "data"
    PAGAMENTO = "pagamento"
    PARCELAS = "parcelas"
    BANDEIRA = "bandeira"
    ENTRADA = "entrada"


def _normalizar(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in decomposto if not unicodedata.combining(c))


_DIAS = r"segunda|terca|quarta|quinta|sexta|sabado|domingo"

_NA_FALA: dict[Assunto, re.Pattern[str]] = {
    Assunto.TROCA: re.compile(
        r"troc|usad|(pra|para) dar|dar (o|um|meu)|na entrada|celular antigo|aparelho antigo"
    ),
    Assunto.DATA: re.compile(
        rf"\b(hoje|hj|amanha|agora|semana|mes|ano que vem|dia \d{{1,2}}|\d{{1,2}}/\d{{1,2}}|"
        rf"{_DIAS}|fim de semana|final de semana|proxim\w*|natal|salario|quando|logo|daqui)\b"
    ),
    Assunto.PAGAMENTO: re.compile(
        r"\b(pix|a vista|avista|dinheiro|especie|cartao|credito|debito|parcel\w*|\d{1,2} ?x|"
        r"vezes|boleto|link|transferencia|entrada)\b"
    ),
    Assunto.PARCELAS: re.compile(r"\b(\d{1,2} ?x|vezes|parcel\w*|a vista|avista)\b"),
    Assunto.BANDEIRA: re.compile(
        r"\b(visa|master\w*|elo|amex|american|hiper\w*|diners|bandeira)\b"
    ),
    Assunto.ENTRADA: re.compile(r"\b(entrada|sinal)\b"),
}

_NA_PERGUNTA: dict[Assunto, re.Pattern[str]] = {
    Assunto.TROCA: re.compile(r"troc|usad"),
    Assunto.DATA: re.compile(r"\b(quando|data|que dia|prazo)\b"),
    Assunto.PAGAMENTO: re.compile(r"\b(pagar|pagamento|pix|debito|credito|a vista)\b"),
    Assunto.PARCELAS: re.compile(r"\b(vezes|parcel\w*)\b"),
    Assunto.BANDEIRA: re.compile(r"\bbandeira\b"),
    Assunto.ENTRADA: re.compile(r"\b(valor|quanto)\b.{0,20}\bentrada\b"),
}

_FRASE = re.compile(r"[^.!?\n]*\?")

_NEGA_TROCA = re.compile(
    r"^\W*(nao|nenhum|nada)\b|"
    r"\b(nao (tenho|vou|quero|tem)|sem troca|nada (pra|para) (dar|trocar))\b"
)
_TENHO_APARELHO = re.compile(
    r"\btenho (um|uma|o|a)\b.{0,20}\b(iphone|galaxy|samsung|xiaomi|redmi|motorola|moto)\b"
)
_AFIRMA = re.compile(r"\b(sim|tenho|vou dar|quero dar|claro|isso|uhum|aham|bora|pode ser)\b")
_APARELHO = re.compile(
    r"\b(iphone|galaxy|samsung|xiaomi|redmi|motorola|moto|\d{1,2} ?(pro|max|plus|mini)?)\b"
)


def fala_cita(assunto: Assunto, fala: str) -> bool:
    """A fala do cliente toca no assunto ("compro hoje" cita a data; "quero o cinza", nada)."""
    return _NA_FALA[assunto].search(_normalizar(fala)) is not None


def assuntos_perguntados(resposta: str) -> frozenset[Assunto]:
    """Os assuntos das frases com "?" da resposta da IA (o que o cliente vai responder)."""
    perguntas = " ".join(_FRASE.findall(_normalizar(resposta)))
    return frozenset(a for a, p in _NA_PERGUNTA.items() if p.search(perguntas))


def afirma_troca(fala: str, *, perguntou: bool) -> bool:
    """O cliente disse que tem aparelho para a troca? Citou a troca, ou a IA perguntou e ele
    respondeu que sim ou com o aparelho. Negativa ("nao tenho") nunca conta."""
    normal = _normalizar(fala)
    if _NEGA_TROCA.search(normal):
        return False
    if fala_cita(Assunto.TROCA, fala) or _TENHO_APARELHO.search(normal):
        return True
    return perguntou and (
        _AFIRMA.search(normal) is not None or _APARELHO.search(normal) is not None
    )
