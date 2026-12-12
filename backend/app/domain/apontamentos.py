"""Erros apontados pela loja e regras da equipe (spec 033). Puro: sem IO.

A loja aponta uma mensagem da IA com a resposta certa (correcao obrigatoria, motivo opcional); a
equipe decide (`virou_regra`, `nao_e_erro` ou `resolvido`) com uma nota. Enquanto esta pendente a
loja pode editar ou retirar; depois de decidido, trava. As regras da equipe sao textos por loja
(ate `LIMITE_REGRAS`, de ate `TAMANHO_MAX_REGRA` caracteres) que entram no prompt da loja.
"""

from __future__ import annotations

from enum import StrEnum

TAMANHO_MAX_CORRECAO = 2000
TAMANHO_MAX_MOTIVO = 1000
TAMANHO_MAX_NOTA = 1000
LIMITE_REGRAS = 30
TAMANHO_MAX_REGRA = 300


class SituacaoApontamento(StrEnum):
    PENDENTE = "pendente"
    VIROU_REGRA = "virou_regra"
    NAO_E_ERRO = "nao_e_erro"
    RESOLVIDO = "resolvido"


class OrigemApontamento(StrEnum):
    CONVERSA = "conversa"
    SIMULADOR = "simulador"


class ApontamentoInvalido(Exception):
    """Campo fora da regra (vazio ou longo demais); `campo` diz qual, para o 422 da API."""

    def __init__(self, campo: str, mensagem: str) -> None:
        super().__init__(f"{campo}: {mensagem}")
        self.campo = campo
        self.mensagem = mensagem


class ApontamentoTravado(Exception):
    """Editar, retirar ou decidir um apontamento que ja nao esta pendente."""

    def __init__(self) -> None:
        super().__init__("O apontamento ja foi decidido pela equipe.")


class LimiteDeRegras(Exception):
    """A loja ja tem `LIMITE_REGRAS` regras da equipe."""

    def __init__(self) -> None:
        super().__init__(
            f"A loja ja tem {LIMITE_REGRAS} regras; consolide algumas antes de criar outra."
        )


def _opcional(texto: str | None, campo: str, limite: int, rotulo: str) -> str | None:
    limpo = (texto or "").strip()
    if not limpo:
        return None
    if len(limpo) > limite:
        raise ApontamentoInvalido(campo, f"{rotulo} aceita no maximo {limite} caracteres")
    return limpo


def validar_apontamento(correcao: str, motivo: str | None) -> tuple[str, str | None]:
    """Corta espacos; a correcao e obrigatoria; motivo em branco vira `None`."""
    certa = _opcional(correcao, "correcao", TAMANHO_MAX_CORRECAO, "A resposta certa")
    if certa is None:
        raise ApontamentoInvalido("correcao", "Escreva a resposta certa")
    return certa, _opcional(motivo, "motivo", TAMANHO_MAX_MOTIVO, "O motivo")


def validar_regra(texto: str) -> str:
    limpo = _opcional(texto, "regra", TAMANHO_MAX_REGRA, "A regra")
    if limpo is None:
        raise ApontamentoInvalido("regra", "Escreva a regra")
    return limpo


def conferir_limite_regras(quantidade_atual: int) -> None:
    """Levanta `LimiteDeRegras` se a loja nao pode ganhar outra regra."""
    if quantidade_atual >= LIMITE_REGRAS:
        raise LimiteDeRegras


def pode_editar(situacao: SituacaoApontamento) -> bool:
    return situacao is SituacaoApontamento.PENDENTE


def conferir_pendente(situacao: SituacaoApontamento) -> None:
    """Editar, retirar e decidir so valem a partir de pendente."""
    if not pode_editar(situacao):
        raise ApontamentoTravado


def decidir(
    atual: SituacaoApontamento, nova: SituacaoApontamento, nota: str | None
) -> tuple[SituacaoApontamento, str | None]:
    """Transicao de decisao: so de pendente para uma das tres decididas. Devolve a nota validada."""
    conferir_pendente(atual)
    if nova is SituacaoApontamento.PENDENTE:
        raise ApontamentoInvalido("situacao", "Escolha vira regra, não é erro ou já resolvido")
    return nova, _opcional(nota, "nota", TAMANHO_MAX_NOTA, "A nota")
