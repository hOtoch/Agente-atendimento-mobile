"""Teto de desconto em % do preco na config de preco (spec 024, issue #406)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.application.config.entradas import EntradaPreco
from app.application.config.memoria import criar_casos_em_memoria
from app.application.config.modelos import ErrosDeValidacao

D = Decimal


def preco(**sobre: object) -> EntradaPreco:
    base: dict[str, object] = {
        "max_parcelas": 12,
        "repassa_taxa": True,
        "desconto_pix_tipo": "nenhum",
        "desconto_pix_valor": None,
        "aceita_entrada_mais_cartao": True,
        "desconto_teto": D(100),
        "desconto_degrau": D(50),
        "oportunidade_ativa": False,
        "oportunidade_dias_minimos": 0,
        "oportunidade_valor": D(0),
        "oportunidade_conta_no_teto": False,
    }
    base.update(sobre)
    return EntradaPreco(**base)  # type: ignore[arg-type]


async def test_sem_teto_pct_fica_nulo_comportamento_atual() -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    config = await casos.atualizar_preco(loja, preco())
    assert config.politica.teto_pct is None


@pytest.mark.parametrize("pct", [D("0.01"), D("5"), D("7.5"), D("100")])
async def test_teto_pct_valido_ida_e_volta(pct: Decimal) -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    await casos.atualizar_preco(loja, preco(desconto_teto_pct=pct))
    lido = await casos.obter_preco(loja)
    assert lido is not None
    assert lido.politica.teto_pct == pct


@pytest.mark.parametrize("pct", [D(0), D(-1), D("100.01"), D(250), D("NaN"), D("Infinity")])
async def test_teto_pct_invalido_da_erro_no_campo_em_portugues(pct: Decimal) -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    with pytest.raises(ErrosDeValidacao) as exc:
        await casos.atualizar_preco(loja, preco(desconto_teto_pct=pct))
    assert [e.caminho for e in exc.value.erros] == ["desconto_teto_pct"]
    assert "maior que 0" in exc.value.erros[0].mensagem
