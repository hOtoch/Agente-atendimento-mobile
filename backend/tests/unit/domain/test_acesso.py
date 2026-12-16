"""Regra de acesso as rotas de loja: o dono so a propria; o admin le tudo e altera so o liberado.

Desde a spec 046 a regra tambem olha o papel do login: gerente passa em tudo da propria loja;
vendedor so na area de equipe (conversas); sessao antiga (sem papel) vale como gerente.
"""

from uuid import UUID, uuid4

import pytest

from app.domain.acesso import Area, Escrita, Papel, decidir_acesso_loja

LOJA = uuid4()
OUTRA = uuid4()
METODOS = ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"]


def _decidir(
    *,
    sessao: UUID | None,
    papel: Papel | None = Papel.GERENTE,
    admin_ativo: bool = False,
    metodo: str = "GET",
    escrita: Escrita = Escrita.SO_LOJA,
    area: Area = Area.GERENTE,
    url: UUID = LOJA,
) -> bool:
    return decidir_acesso_loja(
        loja_da_url=url,
        loja_da_sessao=sessao,
        papel=papel,
        admin_ativo=admin_ativo,
        metodo=metodo,
        escrita=escrita,
        area=area,
    )


@pytest.mark.parametrize("area", list(Area))
@pytest.mark.parametrize("escrita", list(Escrita))
@pytest.mark.parametrize("metodo", METODOS)
def test_gerente_acessa_a_propria_loja_em_qualquer_area_e_metodo(
    metodo: str, escrita: Escrita, area: Area
) -> None:
    assert _decidir(sessao=LOJA, metodo=metodo, escrita=escrita, area=area)


@pytest.mark.parametrize("area", list(Area))
@pytest.mark.parametrize("metodo", METODOS)
def test_sessao_sem_papel_vale_como_gerente(metodo: str, area: Area) -> None:
    """Sessao aberta antes da migration 0030 nao tem papel: era o dono, vale como gerente."""
    assert _decidir(sessao=LOJA, papel=None, metodo=metodo, area=area)


@pytest.mark.parametrize("escrita", list(Escrita))
@pytest.mark.parametrize("metodo", METODOS)
def test_vendedor_acessa_so_a_area_de_equipe(metodo: str, escrita: Escrita) -> None:
    assert _decidir(
        sessao=LOJA, papel=Papel.VENDEDOR, metodo=metodo, escrita=escrita, area=Area.EQUIPE
    )
    assert not _decidir(
        sessao=LOJA, papel=Papel.VENDEDOR, metodo=metodo, escrita=escrita, area=Area.GERENTE
    )


@pytest.mark.parametrize("area", list(Area))
@pytest.mark.parametrize("papel", [Papel.GERENTE, Papel.VENDEDOR, None])
@pytest.mark.parametrize("metodo", ["GET", "POST", "DELETE"])
def test_ninguem_da_loja_acessa_outra_loja(metodo: str, papel: Papel | None, area: Area) -> None:
    assert not _decidir(sessao=OUTRA, papel=papel, metodo=metodo, area=area)


def test_dono_nao_ganha_acesso_por_admin_ativo() -> None:
    assert not _decidir(sessao=OUTRA, admin_ativo=True)


@pytest.mark.parametrize("area", list(Area))
@pytest.mark.parametrize("escrita", list(Escrita))
@pytest.mark.parametrize("metodo", ["GET", "HEAD", "get"])
def test_admin_ativo_le_qualquer_rota(metodo: str, escrita: Escrita, area: Area) -> None:
    assert _decidir(
        sessao=None, papel=None, admin_ativo=True, metodo=metodo, escrita=escrita, area=area
    )


@pytest.mark.parametrize("area", list(Area))
@pytest.mark.parametrize("metodo", ["POST", "PUT", "PATCH", "DELETE", "post"])
def test_admin_ativo_altera_so_onde_e_liberado(metodo: str, area: Area) -> None:
    assert _decidir(
        sessao=None,
        papel=None,
        admin_ativo=True,
        metodo=metodo,
        escrita=Escrita.ADMIN_ALTERA,
        area=area,
    )
    assert not _decidir(
        sessao=None,
        papel=None,
        admin_ativo=True,
        metodo=metodo,
        escrita=Escrita.SO_LOJA,
        area=area,
    )


@pytest.mark.parametrize("area", list(Area))
@pytest.mark.parametrize("escrita", list(Escrita))
@pytest.mark.parametrize("metodo", ["GET", "POST"])
def test_sessao_sem_loja_e_sem_admin_ativo_e_recusada(
    metodo: str, escrita: Escrita, area: Area
) -> None:
    assert not _decidir(
        sessao=None, papel=None, admin_ativo=False, metodo=metodo, escrita=escrita, area=area
    )
