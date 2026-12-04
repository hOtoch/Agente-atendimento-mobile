"""Estilo do turno: o tom do cliente combinado com o perfil da loja. Dominio puro, sem IO.

O CODIGO decide um unico estilo por turno (tom, emoji, de quem vem e se espelha o vocativo);
o LLM so recebe a linha pronta. Sem perfil da loja, o resultado e o do `registro` de sempre.

- Sem perfil: segue o cliente (mesma linha de `linha_de_registro`).
- Perfil com rapport: cliente neutro (ou sem tom detectado) fala no tom da loja; cliente formal,
  informal ou de giria e espelhado, mas a loja que nao usa emoji continua sem emoji.
- Perfil sem rapport: vale sempre a loja, sem espelhar tom nem apelido; so o tratamento que o
  cliente pediu (ex.: "senhor") se mantem.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from app.domain.perfil_atendimento import TomPartida, UsoEmoji
from app.domain.registro import Registro, VocativoDaResposta, linha_de_registro


class FonteEstilo(StrEnum):
    LOJA = "loja"
    CLIENTE = "cliente"


class PoliticaEmoji(StrEnum):
    NUNCA = "nunca"  # "Não use emoji."
    UM = "um"  # no maximo um por mensagem, quando combinar
    LIVRE = "livre"  # a vontade, ligado ao que a frase diz


@dataclass(frozen=True, slots=True)
class EstiloLoja:
    tom: TomPartida
    emoji: UsoEmoji
    rapport: bool


@dataclass(frozen=True, slots=True)
class EstiloTurno:
    tom: Registro  # tom efetivo desta resposta
    emoji: PoliticaEmoji
    fonte: FonteEstilo
    espelha_vocativo: bool


TOM_DA_LOJA: Final[dict[TomPartida, Registro]] = {
    TomPartida.FORMAL: Registro.FORMAL,
    TomPartida.NEUTRO: Registro.NEUTRO,
    TomPartida.DESCONTRAIDO: Registro.INFORMAL,
}

_POLITICA_DA_LOJA: Final[dict[UsoEmoji, PoliticaEmoji]] = {
    UsoEmoji.NENHUM: PoliticaEmoji.NUNCA,
    UsoEmoji.POUCOS: PoliticaEmoji.UM,
    UsoEmoji.BASTANTE: PoliticaEmoji.LIVRE,
}

# Frases fixas por valor de tom e de emoji do perfil (o prompt base as usa no bloco de voz).
FRASE_TOM: Final[dict[TomPartida, str]] = {
    TomPartida.FORMAL: "formal, educado e cuidadoso, sem gírias nem abreviações",
    TomPartida.NEUTRO: "cordial e claro, sem formalidade excessiva e sem gírias",
    TomPartida.DESCONTRAIDO: "descontraído e próximo, com linguagem do dia a dia",
}

FRASE_EMOJI: Final[dict[UsoEmoji, str]] = {
    UsoEmoji.NENHUM: "nunca use emoji, mesmo que o cliente use.",
    UsoEmoji.POUCOS: "use poucos, no máximo um por mensagem e só quando combinar com o assunto.",
    UsoEmoji.BASTANTE: "pode usar com frequência, de forma natural e ligada ao que a frase diz.",
}

_FRASE_POLITICA: Final[dict[PoliticaEmoji, str]] = {
    PoliticaEmoji.NUNCA: "Não use emoji.",
    PoliticaEmoji.UM: "Use no máximo um emoji pontual por mensagem, quando combinar.",
    PoliticaEmoji.LIVRE: "Pode usar emoji com frequência, ligado ao que a frase diz.",
}


def _emoji_do_cliente(registro: Registro, cliente_usa_emoji: bool) -> PoliticaEmoji:
    libera = cliente_usa_emoji and registro is not Registro.FORMAL
    return PoliticaEmoji.UM if libera else PoliticaEmoji.NUNCA


def estilo_do_turno(
    registro_cliente: Registro | None,
    cliente_usa_emoji: bool,
    loja: EstiloLoja | None,
) -> EstiloTurno | None:
    """Estilo unico do turno; None so quando nao ha tom do cliente nem perfil (sem nota)."""
    if loja is None:
        if registro_cliente is None:
            return None
        return EstiloTurno(
            tom=registro_cliente,
            emoji=_emoji_do_cliente(registro_cliente, cliente_usa_emoji),
            fonte=FonteEstilo.CLIENTE,
            espelha_vocativo=True,
        )
    if not loja.rapport:
        return EstiloTurno(
            tom=TOM_DA_LOJA[loja.tom],
            emoji=_POLITICA_DA_LOJA[loja.emoji],
            fonte=FonteEstilo.LOJA,
            espelha_vocativo=False,
        )
    if registro_cliente is None or registro_cliente is Registro.NEUTRO:
        return EstiloTurno(
            tom=TOM_DA_LOJA[loja.tom],
            emoji=_POLITICA_DA_LOJA[loja.emoji],
            fonte=FonteEstilo.LOJA,
            espelha_vocativo=True,
        )
    emoji = (
        PoliticaEmoji.NUNCA
        if loja.emoji is UsoEmoji.NENHUM
        else _emoji_do_cliente(registro_cliente, cliente_usa_emoji)
    )
    return EstiloTurno(
        tom=registro_cliente, emoji=emoji, fonte=FonteEstilo.CLIENTE, espelha_vocativo=True
    )


def linha_de_estilo(
    estilo: EstiloTurno,
    *,
    loja: EstiloLoja | None,
    tratamento: str | None,
    vocativo: VocativoDaResposta | None,
) -> str:
    """Instrucao do turno sobre como falar: a do cliente (igual a de sempre) ou a da loja."""
    if estilo.fonte is FonteEstilo.CLIENTE:
        return linha_de_registro(
            estilo.tom,
            tratamento=tratamento,
            usa_emoji=estilo.emoji is PoliticaEmoji.UM,
            vocativo=vocativo,
        )
    if loja is None:
        raise ValueError("o estilo da loja exige o perfil da loja")
    partes = [
        f"Estilo desta resposta (o da loja): {FRASE_TOM[loja.tom]}.",
        _FRASE_POLITICA[estilo.emoji],
    ]
    if tratamento:
        partes.append(f"Trate o cliente por '{tratamento}' em todas as respostas.")
    elif estilo.espelha_vocativo and vocativo is not None:
        if vocativo.palavra:
            partes.append(f"Nesta resposta, chame-o de '{vocativo.palavra}' uma vez.")
        else:
            partes.append(
                "Nesta resposta, não chame o cliente de nenhum apelido (irmão, mano, parceiro...)."
            )
    return " ".join(partes)
