import pytest

from app.domain.negociacao_fala import ameaca_ir_embora, cita_concorrente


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
