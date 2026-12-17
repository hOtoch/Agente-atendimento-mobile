"""Validacao da sugestao da IA, teto diario e alertas do cadastro do ERP (spec 042, EQ-300)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.domain.cadastro_erp import AlertaErp, SugestaoCadastro
from app.domain.cadastro_erp_validacao import (
    CAPACIDADES_CONHECIDAS,
    avaliar_alertas,
    caiu_mais_da_metade,
    pode_sugerir,
    sugestao_completa,
    validar_sugestao,
)
from app.domain.estoque import Condicao
from app.domain.valores import Capacidade

MARCAS = ("Apple", "Samsung", "Xiaomi", "Motorola")
_C128 = Capacidade(128)
AGORA = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


def _bruta(
    modelo: str = "iPhone 13",
    marca: str | None = "Apple",
    capacidade: Capacidade | None = _C128,
    condicao: Condicao | None = Condicao.SEMINOVO,
    cor: str | None = "Preto",
) -> SugestaoCadastro:
    return SugestaoCadastro(
        modelo=modelo, marca=marca, capacidade=capacidade, condicao=condicao, cor=cor
    )


def test_capacidades_conhecidas() -> None:
    assert [int(c) for c in sorted(CAPACIDADES_CONHECIDAS)] == [
        8,
        16,
        32,
        64,
        128,
        256,
        512,
        1024,
        2048,
    ]


def test_sugestao_valida_passa_inalterada() -> None:
    bruta = _bruta()
    assert validar_sugestao(bruta, MARCAS) == bruta


@pytest.mark.parametrize(
    "modelo",
    ["", "   ", "x" * 81, "iPhone 12345678", "Galaxy 99999999999 Ultra"],
)
def test_modelo_invalido_devolve_none(modelo: str) -> None:
    assert validar_sugestao(_bruta(modelo=modelo), MARCAS) is None


def test_modelo_com_80_caracteres_e_numero_curto_passa() -> None:
    modelo = "a" * 70 + " 1234567"
    assert len(modelo) == 78
    assert validar_sugestao(_bruta(modelo=modelo), MARCAS) is not None
    assert validar_sugestao(_bruta(modelo="b" * 80), MARCAS) is not None


def test_modelo_e_aparado() -> None:
    resultado = validar_sugestao(_bruta(modelo="  iPhone 13  "), MARCAS)
    assert resultado is not None
    assert resultado.modelo == "iPhone 13"


def test_capacidade_fora_da_lista_vira_none_e_mantem_o_resto() -> None:
    resultado = validar_sugestao(_bruta(capacidade=Capacidade(100)), MARCAS)
    assert resultado is not None
    assert resultado.capacidade is None
    assert resultado.modelo == "iPhone 13"
    assert resultado.marca == "Apple"
    assert resultado.condicao == Condicao.SEMINOVO
    assert resultado.cor == "Preto"


def test_capacidade_em_tb_conhecida_passa() -> None:
    resultado = validar_sugestao(_bruta(capacidade=Capacidade("1TB")), MARCAS)
    assert resultado is not None
    assert resultado.capacidade == 1024


def test_marca_fora_da_lista_vira_none() -> None:
    resultado = validar_sugestao(_bruta(marca="Nokia"), MARCAS)
    assert resultado is not None
    assert resultado.marca is None
    assert resultado.capacidade == 128


@pytest.mark.parametrize(
    ("marca", "esperada"),
    [("apple", "Apple"), ("SAMSUNG", "Samsung"), ("  xiaomi ", "Xiaomi"), ("motoróla", "Motorola")],
)
def test_marca_sem_caixa_e_sem_acento_devolve_a_grafia_da_lista(marca: str, esperada: str) -> None:
    resultado = validar_sugestao(_bruta(marca=marca), MARCAS)
    assert resultado is not None
    assert resultado.marca == esperada


def test_marca_com_acento_na_lista_casa_sem_acento() -> None:
    resultado = validar_sugestao(_bruta(marca="lg electronics"), ("LG Électronics",))
    assert resultado is not None
    assert resultado.marca == "LG Électronics"


def test_marca_none_continua_none() -> None:
    resultado = validar_sugestao(_bruta(marca=None), MARCAS)
    assert resultado is not None
    assert resultado.marca is None


def test_campos_opcionais_none_sao_mantidos() -> None:
    resultado = validar_sugestao(_bruta(capacidade=None, condicao=None, cor=None), MARCAS)
    assert resultado is not None
    assert resultado.capacidade is None
    assert resultado.condicao is None
    assert resultado.cor is None


def test_pode_sugerir_respeita_o_teto() -> None:
    assert pode_sugerir(0, 100) is True
    assert pode_sugerir(99, 100) is True
    assert pode_sugerir(100, 100) is False
    assert pode_sugerir(150, 100) is False
    assert pode_sugerir(0, 0) is False


def test_caiu_mais_da_metade() -> None:
    assert caiu_mais_da_metade(120, 300) is True
    assert caiu_mais_da_metade(150, 300) is False
    assert caiu_mais_da_metade(0, 300) is True


@pytest.mark.parametrize("ultimo_bom", [None, 0])
def test_sem_ultimo_bom_nao_cai(ultimo_bom: int | None) -> None:
    assert caiu_mais_da_metade(0, ultimo_bom) is False


def test_alerta_nada_importado() -> None:
    alertas = avaliar_alertas(
        importados_ultima=0, queda_forte=False, pendente_mais_antigo=None, agora=AGORA
    )
    assert alertas == frozenset({AlertaErp.NADA_IMPORTADO})


def test_sem_leitura_nao_alerta_nada_importado() -> None:
    alertas = avaliar_alertas(
        importados_ultima=None, queda_forte=False, pendente_mais_antigo=None, agora=AGORA
    )
    assert alertas == frozenset()


def test_alerta_queda_forte() -> None:
    alertas = avaliar_alertas(
        importados_ultima=100, queda_forte=True, pendente_mais_antigo=None, agora=AGORA
    )
    assert alertas == frozenset({AlertaErp.QUEDA_FORTE})


def test_alerta_pendentes_antigos_so_acima_de_24h() -> None:
    mais_de_24h = avaliar_alertas(
        importados_ultima=10,
        queda_forte=False,
        pendente_mais_antigo=AGORA - timedelta(hours=24, minutes=1),
        agora=AGORA,
    )
    exato = avaliar_alertas(
        importados_ultima=10,
        queda_forte=False,
        pendente_mais_antigo=AGORA - timedelta(hours=24),
        agora=AGORA,
    )
    recente = avaliar_alertas(
        importados_ultima=10,
        queda_forte=False,
        pendente_mais_antigo=AGORA - timedelta(hours=1),
        agora=AGORA,
    )
    assert mais_de_24h == frozenset({AlertaErp.PENDENTES_ANTIGOS})
    assert exato == frozenset()
    assert recente == frozenset()


def test_alertas_combinados() -> None:
    alertas = avaliar_alertas(
        importados_ultima=0,
        queda_forte=True,
        pendente_mais_antigo=AGORA - timedelta(days=3),
        agora=AGORA,
    )
    assert alertas == frozenset(AlertaErp)


def test_nada_a_alertar_devolve_vazio() -> None:
    alertas = avaliar_alertas(
        importados_ultima=50, queda_forte=False, pendente_mais_antigo=None, agora=AGORA
    )
    assert alertas == frozenset()


# --- sugestao_completa (spec 049: so a completa pode ser confirmada em lote) ---


def test_sugestao_completa_exige_modelo_marca_capacidade_e_condicao() -> None:
    assert sugestao_completa(_bruta())


def test_sugestao_completa_nao_exige_cor() -> None:
    assert sugestao_completa(_bruta(cor=None))


@pytest.mark.parametrize(
    "campos",
    [
        {"modelo": ""},
        {"modelo": "   "},
        {"marca": None},
        {"capacidade": None},
        {"condicao": None},
    ],
)
def test_sugestao_incompleta(campos: dict[str, object]) -> None:
    assert not sugestao_completa(_bruta(**campos))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("modelo", "marca", "esperado"),
    [
        ("Motorola G6 Plus", "Motorola", "G6 Plus"),
        ("motorola g6 plus", "Motorola", "g6 plus"),
        ("Samsung A17", "Samsung", "A17"),
        ("Moto G9", "Motorola", "Moto G9"),
        ("iPhone 13", "Apple", "iPhone 13"),
        ("Samsung", "Samsung", "Samsung"),
    ],
)
def test_sugestao_sem_marca_no_inicio(modelo: str, marca: str, esperado: str) -> None:
    """Caso de 2026-12-17 (Laviola): a IA sugeriu "Motorola G6 Plus" com marca Motorola."""
    valida = validar_sugestao(_bruta(modelo=modelo, marca=marca), MARCAS)
    assert valida is not None
    assert valida.modelo == esperado
