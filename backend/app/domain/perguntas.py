"""Perguntas prontas da qualificacao, no tom do turno (spec 050). Dominio puro, sem IO.

O CODIGO escolhe a versao da pergunta (formal, neutra ou descontraida) pela fonte e pelo tom do
estilo do turno, e poe o emoji pela politica do turno; o LLM so repassa o texto pronto.

- Fonte diferente de `LOJA` (sem perfil, ou rapport seguindo o cliente): o texto de sempre, com
  "Pra" para o cliente informal ou de giria e "Para" para os outros. Nada muda para quem nao tem
  perfil de atendimento.
- Fonte `LOJA`: a versao vem do tom da loja; o emoji da pergunta entra no fim so na politica
  `LIVRE` (nas demais, a IA cuida do emoji do resto da mensagem).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from app.domain.cores import familia_da_cor
from app.domain.estilo import FonteEstilo, PoliticaEmoji
from app.domain.registro import Registro


class Pergunta(StrEnum):
    USO = "uso"
    CAPACIDADE = "capacidade"
    CONDICAO = "condicao"
    COR = "cor"
    DATA = "data"
    TROCA = "troca"
    PAGAMENTO = "pagamento"


@dataclass(frozen=True, slots=True)
class _Versao:
    """`prefixo` e a justificativa ("Para te passar o valor certinho, "); `corpo` e a pergunta.
    Sem motivo, o prefixo cai e o corpo ganha maiuscula. `{lista}` so na cor."""

    corpo: str
    prefixo: str = ""


_FORMAL: Final = "formal"
_NEUTRO: Final = "neutro"
_DESCONTRAIDO: Final = "descontraido"

_VERSOES: Final[dict[Pergunta, dict[str, _Versao]]] = {
    Pergunta.USO: {
        _FORMAL: _Versao(
            "como pretende usar o aparelho: fotos, jogos, trabalho?",
            "Para lhe indicar a melhor opção, ",
        ),
        _NEUTRO: _Versao(
            "como você vai usar o aparelho: fotos, jogos, trabalho?",
            "Para te indicar a melhor opção, ",
        ),
        _DESCONTRAIDO: _Versao(
            "vai usar mais pra quê, fotos, jogos, trabalho?", "Pra eu te indicar o ideal: "
        ),
    },
    Pergunta.CAPACIDADE: {
        _FORMAL: _Versao(
            "qual capacidade de armazenamento prefere?", "Para lhe passar o valor correto, "
        ),
        _NEUTRO: _Versao(
            "qual capacidade de armazenamento você prefere?", "Para te passar o valor certinho, "
        ),
        _DESCONTRAIDO: _Versao(
            "qual capacidade você quer?", "Pra eu te passar o valor certinho, me fala: "
        ),
    },
    Pergunta.CONDICAO: {
        _FORMAL: _Versao(
            "prefere o aparelho novo ou o seminovo?", "Para lhe passar o valor correto, "
        ),
        _NEUTRO: _Versao("você prefere o novo ou o seminovo?", "Para te passar o valor certinho, "),
        _DESCONTRAIDO: _Versao(
            "vai de novo ou seminovo?", "Pra eu te passar o valor certinho, me fala: "
        ),
    },
    Pergunta.DATA: {
        _FORMAL: _Versao("quando pretende fazer a compra?", "Para lhe passar o valor correto, "),
        _NEUTRO: _Versao("quando você pensa em comprar?", "Para te passar o valor certinho, "),
        _DESCONTRAIDO: _Versao(
            "quando você tá pensando em comprar?", "Pra eu te passar o valor certinho, me fala: "
        ),
    },
    Pergunta.COR: {
        _FORMAL: _Versao("qual cor prefere: {lista}?"),
        _NEUTRO: _Versao("qual cor você prefere: {lista}?"),
        _DESCONTRAIDO: _Versao("e a cor, qual curtiu mais: {lista}?"),
    },
    Pergunta.TROCA: {
        _FORMAL: _Versao("possui algum aparelho para oferecer na troca?"),
        _NEUTRO: _Versao("você tem algum aparelho para dar na troca?"),
        _DESCONTRAIDO: _Versao("tem algum aparelho pra dar na troca?"),
    },
    Pergunta.PAGAMENTO: {
        _FORMAL: _Versao("prefere pagar à vista ou deseja que eu faça uma simulação?"),
        _NEUTRO: _Versao("você prefere pagar à vista ou quer que eu faça uma simulação?"),
        _DESCONTRAIDO: _Versao("vai pagar à vista ou quer que eu simule as parcelas?"),
    },
}

_EMOJI: Final[dict[Pergunta, str]] = {
    Pergunta.USO: "🤔",
    Pergunta.CAPACIDADE: "📱",
    Pergunta.CONDICAO: "✨",
    Pergunta.DATA: "📅",
    Pergunta.COR: "🎨",
    Pergunta.TROCA: "🔄",
    Pergunta.PAGAMENTO: "💳",
}

# Cor sem a lista (a etapa de cores do estoque lista as cores acima da pergunta).
_COR_SEM_LISTA: Final[dict[str, str]] = {
    _FORMAL: "Qual cor prefere?",
    _NEUTRO: "Qual cor você prefere?",
    _DESCONTRAIDO: "E a cor, qual curtiu mais?",
}

# A pergunta da condicao sem justificativa, como ja era (`pergunta_pendente.PERGUNTA_CONDICAO`).
_CONDICAO_DE_HOJE: Final = "Prefere o novo ou o seminovo?"


def _leve(tom: Registro | None) -> bool:
    return tom in (Registro.INFORMAL, Registro.GIRIA)


def _coluna_da_loja(tom: Registro | None) -> str:
    if tom is Registro.FORMAL:
        return _FORMAL
    if _leve(tom):
        return _DESCONTRAIDO
    return _NEUTRO


def _lista_de_cores(cores: tuple[str, ...]) -> str:
    """'preto, azul ou branco' (cor comum em minuscula; nome proprio, como 'Desert Titanium', fica
    igual)."""
    nomes = [c.lower() if familia_da_cor(c) == c.lower() else c for c in cores]
    return nomes[0] if len(nomes) == 1 else ", ".join(nomes[:-1]) + f" ou {nomes[-1]}"


def _maiuscula(texto: str) -> str:
    return texto[:1].upper() + texto[1:]


def texto_da_pergunta(
    pergunta: Pergunta,
    *,
    fonte: FonteEstilo | None,
    tom: Registro | None,
    emoji: PoliticaEmoji | None,
    motivo: bool = False,
    cores: tuple[str, ...] = (),
) -> str:
    """O texto da pergunta no estilo do turno. `motivo`: com a justificativa na mesma frase
    ("Para te passar o valor certinho, ..."), usada no bloqueio do preco. `cores`: so na COR."""
    if fonte is not FonteEstilo.LOJA:
        return _texto_de_hoje(pergunta, tom, motivo, cores)
    coluna = _coluna_da_loja(tom)
    if pergunta is Pergunta.COR and not cores:
        texto = _COR_SEM_LISTA[coluna]
    else:
        versao = _VERSOES[pergunta][coluna]
        corpo = versao.corpo.format(lista=_lista_de_cores(cores)) if cores else versao.corpo
        texto = versao.prefixo + corpo if motivo and versao.prefixo else _maiuscula(corpo)
    if emoji is PoliticaEmoji.LIVRE:
        texto = f"{texto} {_EMOJI[pergunta]}"
    return texto


def _texto_de_hoje(
    pergunta: Pergunta, tom: Registro | None, motivo: bool, cores: tuple[str, ...]
) -> str:
    """O texto de sempre (sem perfil da loja): a versao neutra, com 'Pra' para o cliente informal
    ou de giria. Igual, caractere a caractere, ao que `preco.py` e `estoque.py` montavam."""
    pra = "Pra" if _leve(tom) else "Para"
    if pergunta is Pergunta.USO:
        versao = _VERSOES[Pergunta.USO][_NEUTRO]
        return versao.prefixo + versao.corpo if motivo else _maiuscula(versao.corpo)
    if pergunta is Pergunta.COR:
        if not cores:
            return _COR_SEM_LISTA[_NEUTRO]
        return f"Qual cor você prefere: {_lista_de_cores(cores)}?"
    if pergunta is Pergunta.TROCA:
        return (
            "Você tem algum aparelho pra dar na troca?"
            if _leve(tom)
            else "Você tem algum aparelho para dar na troca?"
        )
    if pergunta is Pergunta.PAGAMENTO:
        return _maiuscula(_VERSOES[Pergunta.PAGAMENTO][_NEUTRO].corpo)
    versao = _VERSOES[pergunta][_NEUTRO]
    if motivo:
        return f"{pra} te passar o valor certinho, {versao.corpo}"
    if pergunta is Pergunta.CONDICAO:
        return _CONDICAO_DE_HOJE
    return _maiuscula(versao.corpo)
