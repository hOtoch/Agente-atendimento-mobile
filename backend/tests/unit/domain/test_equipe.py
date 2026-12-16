"""Quem ve cada conversa e quando um gerente pode sair da equipe (spec 046)."""

from uuid import uuid4

import pytest

from app.domain.acesso import Papel
from app.domain.equipe import pode_remover_gerente, pode_ver_lead

EU = uuid4()
OUTRO = uuid4()


def _ver(
    papel: Papel,
    *,
    dono: str,
    do_lead: object,
    meu: object = EU,
) -> bool:
    return pode_ver_lead(
        papel=papel,
        vendedor_do_login=meu,  # type: ignore[arg-type]
        dono=dono,
        vendedor_do_lead=do_lead,  # type: ignore[arg-type]
    )


@pytest.mark.parametrize("dono", ["ia", "vendedor"])
@pytest.mark.parametrize("do_lead", [None, EU, OUTRO])
def test_gerente_ve_tudo(dono: str, do_lead: object) -> None:
    assert _ver(Papel.GERENTE, dono=dono, do_lead=do_lead)
    assert _ver(Papel.GERENTE, dono=dono, do_lead=do_lead, meu=None)


@pytest.mark.parametrize("dono", ["ia", "vendedor"])
def test_vendedor_ve_as_dele(dono: str) -> None:
    assert _ver(Papel.VENDEDOR, dono=dono, do_lead=EU)


@pytest.mark.parametrize("dono", ["ia", "vendedor"])
def test_vendedor_nao_ve_as_de_outro_vendedor(dono: str) -> None:
    assert not _ver(Papel.VENDEDOR, dono=dono, do_lead=OUTRO)


def test_vendedor_ve_a_da_ia_sem_vendedor() -> None:
    assert _ver(Papel.VENDEDOR, dono="ia", do_lead=None)


def test_vendedor_ve_a_aguardando_sem_vendedor() -> None:
    assert _ver(Papel.VENDEDOR, dono="vendedor", do_lead=None)


def test_vendedor_sem_vendedor_ligado_so_ve_as_sem_dono() -> None:
    assert _ver(Papel.VENDEDOR, dono="ia", do_lead=None, meu=None)
    assert not _ver(Papel.VENDEDOR, dono="ia", do_lead=OUTRO, meu=None)


def test_dono_desconhecido_para_vendedor_sem_vendedor_do_lead_nao_aparece() -> None:
    assert not _ver(Papel.VENDEDOR, dono="outro", do_lead=None)


def test_remove_gerente_quando_sobra_outro() -> None:
    a, b = uuid4(), uuid4()
    assert pode_remover_gerente([a, b], a)


def test_nao_remove_ultimo_gerente() -> None:
    a = uuid4()
    assert not pode_remover_gerente([a], a)


def test_alvo_que_nao_e_gerente_ativo_nao_afeta_a_conta() -> None:
    a, b = uuid4(), uuid4()
    assert pode_remover_gerente([a], b)
