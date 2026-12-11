from decimal import Decimal

import pytest

from app.domain.negociacao_fala import (
    ameaca_ir_embora,
    cita_concorrente,
    faz_contraproposta,
    pede_desconto,
    valor_citado,
)


@pytest.mark.parametrize(
    "texto",
    [
        "se não der desconto eu vou embora",
        "Vou comprar em outro lugar",
        "vou comprar em outra loja então",
        "vou comprar em outra",
        "senão eu vou comprar na concorrência",
        "então eu vou embora, está caro",
        "vou desistir da compra",
        "deixa pra lá, está muito caro",
        "VOU EMBORA se não baixar o preço",
        "vou procurar em outro lugar",
        "vou fechar com outra loja",
    ],
)
def test_ameaca_ir_embora_detecta(texto: str) -> None:
    assert ameaca_ir_embora(texto) is True


@pytest.mark.parametrize(
    "texto",
    [
        "vou embora às 18h",  # sem contexto de compra: so informa que sai
        "não vou embora sem o iphone",
        "não vou comprar em outro lugar, quero aqui",
        "quero comprar aqui mesmo",
        "tem desconto?",
        "vou pensar",
        "obrigado, tudo certo",
        "vou passar na loja hoje",
        "",
    ],
)
def test_ameaca_ir_embora_nao_dispara(texto: str) -> None:
    assert ameaca_ir_embora(texto) is False


@pytest.mark.parametrize(
    "texto",
    [
        "na outra loja está R$ 4.999",
        "o concorrente faz por 4.500",
        "vi no site da Magalu por 4.999",
        "lá na Fast Shop tá mais barato",
        "la na loja do centro faz 3.800",
        "Em outra loja o preço é menor",
        "achei mais barato no mercado livre",
    ],
)
def test_cita_concorrente_detecta(texto: str) -> None:
    assert cita_concorrente(texto) is True


@pytest.mark.parametrize(
    "texto",
    [
        "quero um iphone 15",
        "tem desconto?",
        "vou na loja hoje",
        "outra cor, tem?",
        "qual o preço?",
        "lá em casa tem wifi",
        "",
    ],
)
def test_cita_concorrente_nao_dispara(texto: str) -> None:
    assert cita_concorrente(texto) is False


@pytest.mark.parametrize(
    "texto",
    [
        # caso de 2026-12-11 (iPhone 15 Pro Max seminovo com iPhone 12 na troca)
        "Consegue melhorar esse valor?",
        "tem desconto?",
        "faz por menos?",
        "dá pra abaixar um pouco?",
        "me dá um desconto",
        "qual o último preço?",
        "tem como baixar?",
    ],
)
def test_pede_desconto_detecta(texto: str) -> None:
    assert pede_desconto(texto) is True


@pytest.mark.parametrize(
    "texto",
    [
        "3.470 tá puxado",
        "vou pensar",
        "sem desconto mesmo, quero levar",
        "não quero desconto",
        "quero um iphone 15",
        "qual o preço?",
        "pode ser no pix",
        "",
    ],
)
def test_pede_desconto_nao_dispara(texto: str) -> None:
    assert pede_desconto(texto) is False


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("na outra loja está R$ 4.999", Decimal("4999")),
        ("o concorrente faz por 4.500", Decimal("4500")),
        ("vi por 3800,50 no site", Decimal("3800.50")),
        ("se fizer 3.300 no Pix eu fecho hoje", Decimal("3300")),
        ("faz 3300?", Decimal("3300")),
        ("achei por 4 mil", Decimal("4000")),
    ],
)
def test_valor_citado_extrai_o_valor(texto: str, esperado: Decimal) -> None:
    assert valor_citado(texto) == esperado


@pytest.mark.parametrize(
    "texto",
    [
        "vi mais barato em outra loja",
        "quero o de 256gb",
        "iPhone 15 Pro Max 256 GB",
        "em 12x",
        "quero o 15 pro",
        "",
    ],
)
def test_valor_citado_ignora_o_que_nao_e_preco(texto: str) -> None:
    assert valor_citado(texto) is None


@pytest.mark.parametrize(
    "texto",
    [
        "se fizer 3.300 no Pix eu fecho hoje",
        "Faz 3.300 no Pix?",
        "consegue chegar em 3300?",
        "se chegar a R$ 3.300 eu levo",
        "pago 3.300 no pix",
        "fecho por 3000 a vista",
        "pago 3200 no pix",
        "fecho o de 512 por 4000",
        "faz por 4 mil",
        "faz R$ 3.300,00 no pix?",
        "faz 3300? 3300 no pix eu fecho",
    ],
)
def test_faz_contraproposta_detecta(texto: str) -> None:
    assert faz_contraproposta(texto) is True


@pytest.mark.parametrize(
    "texto",
    [
        "3.470 tá puxado",
        "vi mais barato em outra loja",
        "o preço é 3.470?",
        "tem desconto?",
        "quero o de 256gb",
        # revisao do PR #453 (rodada 1): capacidade, parcela, entrada e pagamento dividido
        # nao sao o preco que o cliente propoe
        "fecho o de 512 hoje",
        "deixa o de 512 então",
        "posso pagar 1000 de entrada?",
        "pago 1.500 no pix e o resto no cartão",
        "consegue fazer em 10x de 350?",
        "dou 2 mil de entrada e parcelo o resto",
        "pago em 12 parcelas de 400",
        # revisao do PR #453 (rodada 2): pagamento dividido em dois valores, "o restante" e
        # capacidade sem o "de"
        "pago 1500 no pix e 2000 no cartão",
        "pago 1.500 no pix e o restante no cartão",
        "consigo pagar 2000 agora e 1500 semana que vem",
        "pago 1000 no dinheiro e 2470 no cartão",
        "levo o 512",
        "fecho o 512 hoje",
        # revisao do PR #453 (rodada 3): pagamento dividido com "mil" ou em partes iguais
        "pago 2 mil no pix e 1500 no cartão",
        "pago 1500 no pix e 2 mil no cartão",
        "pago 2 mil no pix e 1.500 no cartão",
        "consigo pagar 2 mil agora e 1500 semana que vem",
        "pago 1500 no pix e 1500 no cartão",
        "pago 1500 agora e 1500 semana que vem",
    ],
)
def test_faz_contraproposta_nao_dispara(texto: str) -> None:
    assert faz_contraproposta(texto) is False
