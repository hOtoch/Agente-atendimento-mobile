"""Regra de acesso as rotas de loja: o dono so a propria; o admin le tudo e altera so o liberado."""

from uuid import UUID, uuid4

import pytest

from app.domain.acesso import Escrita, decidir_acesso_loja

LOJA = uuid4()
OUTRA = uuid4()


def _decidir(
    *,
    sessao: UUID | None,
    admin_ativo: bool = False,
    metodo: str = "GET",
    escrita: Escrita = Escrita.SO_LOJA,
    url: UUID = LOJA,
) -> bool:
    return decidir_acesso_loja(
        loja_da_url=url,
        loja_da_sessao=sessao,
        admin_ativo=admin_ativo,
        metodo=metodo,
        escrita=escrita,
    )


@pytest.mark.parametrize("escrita", list(Escrita))
@pytest.mark.parametrize("metodo", ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"])
def test_dono_acessa_a_propria_loja_em_qualquer_metodo(metodo: str, escrita: Escrita) -> None:
    assert _decidir(sessao=LOJA, metodo=metodo, escrita=escrita)


@pytest.mark.parametrize("escrita", list(Escrita))
@pytest.mark.parametrize("metodo", ["GET", "POST", "DELETE"])
def test_dono_nao_acessa_outra_loja(metodo: str, escrita: Escrita) -> None:
    assert not _decidir(sessao=OUTRA, metodo=metodo, escrita=escrita)


def test_dono_nao_ganha_acesso_por_admin_ativo() -> None:
    assert not _decidir(sessao=OUTRA, admin_ativo=True)


@pytest.mark.parametrize("escrita", list(Escrita))
@pytest.mark.parametrize("metodo", ["GET", "HEAD", "get"])
def test_admin_ativo_le_qualquer_rota(metodo: str, escrita: Escrita) -> None:
    assert _decidir(sessao=None, admin_ativo=True, metodo=metodo, escrita=escrita)


@pytest.mark.parametrize("metodo", ["POST", "PUT", "PATCH", "DELETE", "post"])
def test_admin_ativo_altera_so_onde_e_liberado(metodo: str) -> None:
    assert _decidir(sessao=None, admin_ativo=True, metodo=metodo, escrita=Escrita.ADMIN_ALTERA)
    assert not _decidir(sessao=None, admin_ativo=True, metodo=metodo, escrita=Escrita.SO_LOJA)


@pytest.mark.parametrize("escrita", list(Escrita))
@pytest.mark.parametrize("metodo", ["GET", "POST"])
def test_sessao_sem_loja_e_sem_admin_ativo_e_recusada(metodo: str, escrita: Escrita) -> None:
    assert not _decidir(sessao=None, admin_ativo=False, metodo=metodo, escrita=escrita)
