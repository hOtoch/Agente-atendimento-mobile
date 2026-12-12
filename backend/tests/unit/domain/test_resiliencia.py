"""Regra unica do que fazer quando uma mensagem do cliente ficou sem resposta (spec 031)."""

from datetime import timedelta

import pytest

from app.domain.resiliencia import (
    MAX_TENTATIVAS_POR_MENSAGEM,
    MSG_TURNO_FALHOU,
    SEM_RESPOSTA_APOS,
    AposFalha,
    decidir_apos_falha,
)


def test_primeira_falha_tem_nova_tentativa() -> None:
    assert decidir_apos_falha(1) is AposFalha.NOVA_TENTATIVA


def test_segunda_falha_vai_ao_vendedor() -> None:
    assert decidir_apos_falha(2) is AposFalha.VENDEDOR


@pytest.mark.parametrize("falhas", [3, 4, 10])
def test_falhas_alem_do_limite_seguem_no_vendedor(falhas: int) -> None:
    assert decidir_apos_falha(falhas) is AposFalha.VENDEDOR


def test_sem_falha_registrada_ainda_e_nova_tentativa() -> None:
    assert decidir_apos_falha(0) is AposFalha.NOVA_TENTATIVA


def test_constantes_da_spec() -> None:
    assert MAX_TENTATIVAS_POR_MENSAGEM == 2
    assert timedelta(minutes=5) == SEM_RESPOSTA_APOS
    assert AposFalha.NOVA_TENTATIVA.value == "nova_tentativa"
    assert AposFalha.VENDEDOR.value == "vendedor"
    assert MSG_TURNO_FALHOU == "Vou pedir pro vendedor te responder, ele já te chama."
