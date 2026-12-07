"""Cadastro da spec 011: nota fiscal, garantia por tipo, outras informacoes, moedas e debito."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.application.config.entradas import EntradaPagamento, EntradaPreco
from app.application.config.memoria import criar_casos_em_memoria
from app.application.config.modelos import ErrosDeValidacao, Moeda, PerfilLoja
from app.application.config.validacao import validar_perfil
from app.domain.pagamento import RegraDebito

D = Decimal


def perfil(**campos: object) -> PerfilLoja:
    base: dict[str, object] = {
        "nome_exibicao": "Loja Centro",
        "tom_de_voz": "Direto",
        "endereco": "Rua A, 10",
        "horarios": {"seg-sex": "09:00-18:00"},
        "whatsapp_contato": "5511999990000",
    }
    base.update(campos)
    return PerfilLoja(**base)  # type: ignore[arg-type]


def pagamento(**sobre: object) -> EntradaPagamento:
    base: dict[str, object] = {
        "aceita_pix": True,
        "aceita_debito": True,
        "aceita_credito": True,
        "chave_pix_tipo": None,
        "chave_pix": None,
        "chave_pix_favorecido": None,
    }
    base.update(sobre)
    return EntradaPagamento(**base)  # type: ignore[arg-type]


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


def caminhos(exc: pytest.ExceptionInfo[ErrosDeValidacao]) -> list[str]:
    return [e.caminho for e in exc.value.erros]


# --- perfil -----------------------------------------------------------------------------------


def test_campos_novos_do_perfil_tem_padrao_none() -> None:
    p = perfil()
    assert p.nota_fiscal is None
    assert p.nota_fiscal_observacao is None
    assert p.garantia_novo is None
    assert p.garantia_seminovo is None
    assert p.outras_informacoes is None


@pytest.mark.parametrize(
    ("campo", "limite"),
    [
        ("nota_fiscal_observacao", 200),
        ("garantia_novo", 300),
        ("garantia_seminovo", 300),
        ("outras_informacoes", 1000),
    ],
)
def test_texto_novo_do_perfil_respeita_o_limite(campo: str, limite: int) -> None:
    validar_perfil(perfil(**{campo: "a" * limite}))
    with pytest.raises(ErrosDeValidacao) as exc:
        validar_perfil(perfil(**{campo: "a" * (limite + 1)}))
    assert caminhos(exc) == [campo]


async def test_perfil_novo_ida_e_volta_e_em_branco_vira_none() -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    salvo = await casos.atualizar_perfil(
        loja,
        perfil(
            nota_fiscal=True,
            nota_fiscal_observacao="  Só para CNPJ ",
            garantia_novo="  ",
            garantia_seminovo="90 dias",
            outras_informacoes="Aceitamos encomenda.",
        ),
    )
    assert salvo.nota_fiscal is True
    assert salvo.nota_fiscal_observacao == "Só para CNPJ"
    assert salvo.garantia_novo is None
    assert salvo.garantia_seminovo == "90 dias"
    assert await casos.obter_perfil(loja) == salvo


# --- pagamento: moedas ------------------------------------------------------------------------


async def test_sem_moedas_o_padrao_e_so_real() -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    assert (await casos.obter_pagamento(loja)).moedas == ()
    salvo = await casos.atualizar_pagamento(loja, pagamento())
    assert salvo.moedas == ()


async def test_moedas_ida_e_volta_na_ordem_dada() -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    salvo = await casos.atualizar_pagamento(loja, pagamento(moedas=["guarani", "dolar"]))
    assert salvo.moedas == (Moeda.GUARANI, Moeda.DOLAR)
    assert (await casos.obter_pagamento(loja)).moedas == (Moeda.GUARANI, Moeda.DOLAR)


async def test_moeda_desconhecida_e_recusada_no_campo() -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    with pytest.raises(ErrosDeValidacao) as exc:
        await casos.atualizar_pagamento(loja, pagamento(moedas=["dolar", "euro"]))
    assert caminhos(exc) == ["moedas[1]"]


async def test_moeda_repetida_e_recusada_no_campo() -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    with pytest.raises(ErrosDeValidacao) as exc:
        await casos.atualizar_pagamento(loja, pagamento(moedas=["dolar", "peso", "dolar"]))
    assert caminhos(exc) == ["moedas[2]"]


# --- preco: regra do debito -------------------------------------------------------------------


async def test_preco_sem_regra_do_debito_assume_com_taxa() -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    config = await casos.atualizar_preco(loja, preco())
    assert config.regras.regra_debito is RegraDebito.COM_TAXA
    assert config.regras.desconto_debito_pct == D(0)


async def test_regra_do_debito_ida_e_volta() -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    await casos.atualizar_preco(loja, preco(regra_debito="desconto", desconto_debito_pct=D("3")))
    lido = await casos.obter_preco(loja)
    assert lido is not None
    assert lido.regras.regra_debito is RegraDebito.DESCONTO
    assert lido.regras.desconto_debito_pct == D("3")
    await casos.atualizar_preco(loja, preco(regra_debito="normal"))
    lido = await casos.obter_preco(loja)
    assert lido is not None
    assert lido.regras.regra_debito is RegraDebito.NORMAL
    assert lido.regras.desconto_debito_pct == D(0)


@pytest.mark.parametrize("regra", ["com_taxa", "normal"])
async def test_percentual_do_debito_so_com_a_regra_desconto(regra: str) -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    with pytest.raises(ErrosDeValidacao) as exc:
        await casos.atualizar_preco(loja, preco(regra_debito=regra, desconto_debito_pct=D("3")))
    assert caminhos(exc) == ["desconto_debito_pct"]
    assert await casos.obter_preco(loja) is None


@pytest.mark.parametrize("pct", [D(0), D(-1), D(100), D(250)])
async def test_desconto_do_debito_fora_de_0_a_100_exclusivo(pct: Decimal) -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    with pytest.raises(ErrosDeValidacao) as exc:
        await casos.atualizar_preco(loja, preco(regra_debito="desconto", desconto_debito_pct=pct))
    assert caminhos(exc) == ["desconto_debito_pct"]


async def test_regra_do_debito_desconhecida() -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    with pytest.raises(ErrosDeValidacao) as exc:
        await casos.atualizar_preco(loja, preco(regra_debito="gratis"))
    assert caminhos(exc) == ["regra_debito"]


# --- preco: parcelas sem juros ate N (spec 015) ------------------------------------------------


async def test_preco_sem_sem_juros_ate_assume_1() -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    config = await casos.atualizar_preco(loja, preco())
    assert config.regras.sem_juros_ate == 1


async def test_sem_juros_ate_ida_e_volta() -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    await casos.atualizar_preco(loja, preco(sem_juros_ate=3))
    lido = await casos.obter_preco(loja)
    assert lido is not None
    assert lido.regras.sem_juros_ate == 3


async def test_sem_juros_ate_no_maximo_de_parcelas_e_aceito() -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    config = await casos.atualizar_preco(loja, preco(max_parcelas=6, sem_juros_ate=6))
    assert config.regras.sem_juros_ate == 6


async def test_sem_juros_ate_acima_do_maximo_de_parcelas_da_erro_no_campo() -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    with pytest.raises(ErrosDeValidacao) as exc:
        await casos.atualizar_preco(loja, preco(max_parcelas=6, sem_juros_ate=7))
    assert caminhos(exc) == ["sem_juros_ate"]
    assert "não pode passar do máximo de parcelas" in exc.value.erros[0].mensagem
    assert await casos.obter_preco(loja) is None


@pytest.mark.parametrize("valor", [0, -2])
async def test_sem_juros_ate_menor_que_1_da_erro_no_campo(valor: int) -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    with pytest.raises(ErrosDeValidacao) as exc:
        await casos.atualizar_preco(loja, preco(sem_juros_ate=valor))
    assert caminhos(exc) == ["sem_juros_ate"]
