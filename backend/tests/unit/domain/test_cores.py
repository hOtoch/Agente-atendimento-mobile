"""Cores do cliente: familia em portugues, nome ao cliente e cores pedidas ou recusadas (017)."""

from __future__ import annotations

import pytest

from app.domain.cores import CoresDaFala, cor_ao_cliente, cores_da_fala, familia_da_cor


@pytest.mark.parametrize(
    ("cor", "familia"),
    [
        ("Pink", "rosa"),
        ("rosa", "rosa"),
        ("Black", "preto"),
        ("Space Black", "preto"),
        ("Black Titanium", "preto"),
        ("preta", "preto"),
        ("Blue", "azul"),
        ("Sierra Blue", "azul"),
        ("White", "branco"),
        ("Yellow", "amarelo"),
        ("Red", "vermelho"),
        ("Silver", "prata"),
        ("Desert Titanium", None),
        ("Ultramarine", None),
        ("não informada", None),
        ("", None),
    ],
)
def test_familia_da_cor(cor: str, familia: str | None) -> None:
    assert familia_da_cor(cor) == familia


def test_cor_ao_cliente() -> None:
    """Pink, Black e Blue saem em portugues; nome proprio da Apple fica como esta."""
    assert [cor_ao_cliente(c) for c in ("Pink", "Black", "Blue")] == ["rosa", "preto", "azul"]
    assert cor_ao_cliente("Desert Titanium") == "Desert Titanium"
    assert cor_ao_cliente("Sierra Blue") == "Sierra Blue"
    assert cor_ao_cliente("Ultramarine") == "Ultramarine"
    assert cor_ao_cliente("Preto") == "preto"  # ja em portugues: so padroniza a caixa
    assert cor_ao_cliente("Space Black") == "Space Black"


def test_cores_da_fala_caso_2026_12_08() -> None:
    """Caso de 2026-12-08: a cliente disse que queria um colorido, "nada de preto", e depois
    "tem rosa ou azul?"; a IA separou o iPhone 15 Plus preto. Tambem "e azul nao tem? ou o 15
    normal rosa": o "nao tem" e pergunta, nao recusa o azul."""
    primeira = cores_da_fala("minha amiga tem o 15 e ama, mas queria um colorido, nada de preto")
    assert primeira == CoresDaFala(pedidas=(), recusadas=("preto",))
    segunda = cores_da_fala(
        "hmm uns 3 mil, talvez um pouquinho mais se valer a pena kkk. tem rosa ou azul?"
    )
    assert segunda == CoresDaFala(pedidas=("rosa", "azul"), recusadas=())
    terceira = cores_da_fala("e azul nao tem? ou o 15 normal rosa")
    assert terceira == CoresDaFala(pedidas=("azul", "rosa"), recusadas=())


@pytest.mark.parametrize(
    "fala",
    [
        "nada de preto",
        "sem preto",
        "Não quero preto",
        "nao quero o preto",
        "menos preto",
        "preto não",
        "preto nao, quero outra cor",
        "pode ser qualquer cor, menos a preta",
        "NADA DE PRETO!",
    ],
)
def test_recusa_de_cor(fala: str) -> None:
    assert cores_da_fala(fala) == CoresDaFala(pedidas=(), recusadas=("preto",))


def test_recusa_de_varias_cores_numa_frase() -> None:
    r = cores_da_fala("sem preto nem branco, pode ser?")
    assert r.recusadas == ("preto", "branco")
    assert r.pedidas == ()


def test_recusa_e_pedido_na_mesma_fala() -> None:
    r = cores_da_fala("nada de preto, quero o rosa")
    assert r == CoresDaFala(pedidas=("rosa",), recusadas=("preto",))


def test_tanto_faz_e_vazio() -> None:
    assert cores_da_fala("tanto faz a cor") == CoresDaFala(pedidas=(), recusadas=())
    assert cores_da_fala("") == CoresDaFala(pedidas=(), recusadas=())


@pytest.mark.parametrize(
    ("fala", "pedidas"),
    [
        ("tem rosa ou azul?", ("rosa", "azul")),
        ("queria o preto", ("preto",)),
        ("tem azul nao?", ("azul",)),
        ("tem na cor Pink?", ("rosa",)),
        ("pensando bem, pode ser preto", ("preto",)),
    ],
)
def test_cores_pedidas(fala: str, pedidas: tuple[str, ...]) -> None:
    assert cores_da_fala(fala) == CoresDaFala(pedidas=pedidas, recusadas=())


def test_sem_outra_palavra_no_meio_nao_e_recusa() -> None:
    """ "sem problema, pode ser preta" nao liga o "sem" ao "preta" (palavra entre eles): vira
    pedido. ("sem capinha preta" e cor de acessorio: `test_cor_de_acessorio_nao_conta`.)"""
    assert cores_da_fala("sem problema, pode ser preta") == CoresDaFala(
        pedidas=("preto",), recusadas=()
    )


@pytest.mark.parametrize(
    ("fala", "pedidas", "recusadas"),
    [
        ("nada de preto e quero rosa", ("rosa",), ("preto",)),
        ("sem preto e quero rosa", ("rosa",), ("preto",)),
        ("nada de preto e pode ser azul ou rosa", ("azul", "rosa"), ("preto",)),
        ("não quero preto nem branco", (), ("preto", "branco")),
        ("não pode ser preto", (), ("preto",)),
        # #328: depois de "nem" o verbo continua a recusa
        ("não quero preto nem quero branco", (), ("preto", "branco")),
        ("sem preto nem pode ser branco", (), ("preto", "branco")),
    ],
)
def test_verbo_depois_da_cor_recusada_fecha_a_recusa(
    fala: str, pedidas: tuple[str, ...], recusadas: tuple[str, ...]
) -> None:
    """Revisão do PR #321 (2026-12-08): "nada de preto e quero rosa" recusava também o rosa
    pedido na mesma frase, e o estoque escondia o aparelho rosa. Depois de uma cor recusada, um
    verbo ("quero", "pode ser") fecha a recusa: a cor seguinte é pedida."""
    cores = cores_da_fala(fala)
    assert cores.pedidas == pedidas
    assert cores.recusadas == recusadas


@pytest.mark.parametrize(
    ("fala", "pedidas", "recusadas"),
    [
        ("a mãe dele não gosta de preto", (), ("preto",)),
        ("ela não curte preto", (), ("preto",)),
        ("ele não quer preto", (), ("preto",)),
    ],
)
def test_recusa_na_terceira_pessoa(
    fala: str, pedidas: tuple[str, ...], recusadas: tuple[str, ...]
) -> None:
    """#324 (revisão do PR #321): "não gosta de preto" virava pedido de preto."""
    cores = cores_da_fala(fala)
    assert cores.pedidas == pedidas
    assert cores.recusadas == recusadas


@pytest.mark.parametrize(
    ("fala", "pedidas", "recusadas"),
    [
        ("sem capinha preta", (), ()),
        ("quero o azul e uma capa preta", ("azul",), ()),
        ("tem película da cor preta?", (), ()),
        ("nada de preto, e a capinha rosa", (), ("preto",)),
    ],
)
def test_cor_de_acessorio_nao_conta(
    fala: str, pedidas: tuple[str, ...], recusadas: tuple[str, ...]
) -> None:
    """#324 (revisão do PR #321): "sem capinha preta" virava pedido de preto e desfazia a
    recusa anterior. A cor de um acessório não é pedida nem recusada."""
    cores = cores_da_fala(fala)
    assert cores.pedidas == pedidas
    assert cores.recusadas == recusadas
