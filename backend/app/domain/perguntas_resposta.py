"""Perguntas de uma resposta da IA (spec 037, item 10): quantas a mensagem faz.

O codigo so garantia PELO MENOS uma pergunta (`pergunta_final`, spec 016). Aqui se conta as
perguntas de verdade, para o verificador `uma_pergunta` pedir a reescrita quando a IA manda duas
na mesma mensagem (caso de 2026-12-14). Funcoes puras, sem IO.

Pergunta = frase que termina em "?" seguido de espaco ou do fim do texto (o "?" de uma URL,
`a?id=3`, nao conta). A frase acaba em ponto final, "!" ou "?" seguido de espaco, ou em quebra de
linha; aspas e parenteses depois do "?" ainda fecham a mesma pergunta.

Spec 052 (caso de 2026-12-17): duas oracoes interrogativas ligadas por " e " numa frase so ("Como
posso te chamar e quer conferir esse modelo?") sao duas perguntas. A frase so e dividida quando
as DUAS metades comecam como pergunta (palavra interrogativa ou verbo de pergunta); "Qual cor e
capacidade?" ou "..., mas posso te mostrar o 17 Pro e quer conferir?" continuam sendo uma.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

from app.domain.abertura import e_pergunta_de_cumprimento

_FIM_DE_FRASE = re.compile(r"(?<=[.!?])\s+|\n+")
_TERMINA_EM_PERGUNTA = re.compile(r"\?+[\"')\]*_”’»]*$")


_ABRE_PERGUNTA: Final = re.compile(
    r"^(?:qual|quais|quanto|quantos|quanta|quantas|como|quando|onde|quem|por que|porque|o que|"
    r"que|voce|quer|queria|gostaria|prefere|preferiria|pode|poderia|posso|podemos|tem|tinha|"
    r"vai|vamos|ja|deseja|aceita|topa|precisa|esta|estao|sao|seria|pretende|pensa|usa|"
    r"conhece|consegue)\b"
)
_ENTRE_ORACOES: Final = re.compile(r"\s+e\s+", re.IGNORECASE)
_MIN_PALAVRAS_DA_SEGUNDA: Final = 2


def _sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def _abre_pergunta(oracao: str) -> bool:
    return _ABRE_PERGUNTA.match(_sem_acento(oracao.strip())) is not None


def _dividir_emendadas(frase: str) -> list[str]:
    """Divide em duas perguntas quando ha " e " entre duas oracoes que abrem como pergunta."""
    for achado in _ENTRE_ORACOES.finditer(frase):
        esquerda = frase[: achado.start()].rstrip(" ,;")
        direita = frase[achado.end() :]
        if (
            _abre_pergunta(esquerda)
            and _abre_pergunta(direita)
            and len(direita.split()) >= _MIN_PALAVRAS_DA_SEGUNDA
            and "?" not in esquerda
        ):
            return [f"{esquerda}?", *_dividir_emendadas(direita)]
    return [frase]


def perguntas_da_resposta(texto: str) -> list[str]:
    """As frases do texto que terminam com "?" de verdade, na ordem em que aparecem. Duas
    oracoes interrogativas emendadas por " e " contam como duas (spec 052)."""
    frases = (f.strip() for f in _FIM_DE_FRASE.split(texto))
    perguntas: list[str] = []
    for frase in frases:
        if _TERMINA_EM_PERGUNTA.search(frase):
            perguntas.extend(_dividir_emendadas(frase))
    return perguntas


def mais_de_uma_pergunta(texto: str) -> bool:
    """Duas perguntas ou mais; o cumprimento curto ("tudo bem?") e cortesia e nao conta."""
    reais = [p for p in perguntas_da_resposta(texto) if not e_pergunta_de_cumprimento(p)]
    return len(reais) >= 2
