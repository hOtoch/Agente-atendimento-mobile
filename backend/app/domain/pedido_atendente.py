"""Pedido de falar com uma pessoa e aviso de transferencia: regras puras sobre texto.

`pede_atendente` decide pelo CODIGO se o cliente quer um humano (nao depende de o modelo
perceber); `avisa_transferencia` diz se um texto ja avisa que a conversa vai para a equipe.
"""

from __future__ import annotations

import re
import unicodedata

_ALVO = (
    r"(?:atendentes?|humanos?|humanas?|pessoas?|vendedor(?:es|a)?|gerentes?|responsave(?:l|is)"
    r"|donos?|donas?|alguem|funcionari[oa]s?|consultor(?:a|es)?)"
)
_ALVO_PEDIDO = (
    r"(?:atendentes?|humanos?|humanas?|pessoas?|vendedor(?:es|a)?|gerentes?|responsave(?:l|is))"
)
_ARTIGO = r"(?:(?:um|uma|o|a|algum|alguma|outro|outra)\s+)?"
_NAO_EMPRESA = r"(?!\s+(?:juridica|fisica|juridicas|fisicas)\b)"

_PADROES_PEDIDO = tuple(
    re.compile(p)
    for p in (
        # "quero falar com atendente", "falar com uma pessoa", "falar direto com o gerente"
        rf"\bfalar\s+(?:direto\s+)?(?:com|c)\s+{_ARTIGO}{_ALVO}\b{_NAO_EMPRESA}",
        # "quero um atendente", "preciso de uma pessoa", "prefiro o vendedor"
        rf"\b(?:quero|queria|preciso|precisava|prefiro|gostaria)\s+(?:de\s+)?{_ARTIGO}"
        rf"{_ALVO_PEDIDO}\b{_NAO_EMPRESA}",
        # "chama um vendedor", "me passa pra um atendente", "pode me transferir para o gerente"
        rf"\b(?:chama|chame|chamar|passa|passe|passar|transfere|transfira|transferir|encaminha"
        rf"|encaminhe|encaminhar)\s+(?:(?:me|eu|ele)\s+)?(?:(?:pra|para|p|pro|com)\s+)?{_ARTIGO}"
        rf"{_ALVO_PEDIDO}\b{_NAO_EMPRESA}",
        r"\bhumanos?\b",
        r"\bpessoa\s+(?:de\s+verdade|real)\b",
        # "tem alguem ai?", "ninguem me atende"
        r"\balguem\s+(?:ai|ae|por\s+ai)\b",
        r"\bninguem\s+(?:me\s+)?(?:atende|responde)\b",
        # a mensagem inteira e so o pedido
        r"^(?:atendente|vendedor|gerente|pessoa)$",
    )
)

_PADRAO_AVISO = re.compile(
    r"\b(?:vendedor(?:es|a)?|atendentes?|especialistas?|consultor(?:a|es)?|gerentes?|equipe|colegas?"
    r"|alguem\s+da\s+(?:loja|equipe|nossa\s+equipe))\b"
)


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    so_palavras = re.sub(r"[^a-z0-9]+", " ", sem_acento.lower())
    return " ".join(so_palavras.split())


def pede_atendente(texto: str) -> bool:
    """O cliente pede para falar com uma pessoa? ("pessoa juridica" e afins nao contam.)"""
    normal = _normalizar(texto)
    if not normal:
        return False
    return any(p.search(normal) for p in _PADROES_PEDIDO)


def avisa_transferencia(texto: str) -> bool:
    """O texto avisa o cliente de que a conversa segue com a equipe da loja?"""
    normal = _normalizar(texto)
    return bool(normal) and _PADRAO_AVISO.search(normal) is not None
