"""Perguntas prontas das pendencias da ficha (spec 016): frases, ordem, pular e despedida."""

from __future__ import annotations

from datetime import date

import pytest

from app.domain.ficha import Ficha, Pendencia, TipoPagamento, pendencias
from app.domain.pergunta_pendente import (
    NUNCA_PERGUNTADAS,
    PERGUNTA_CONDICAO,
    e_despedida,
    pergunta_da_pendencia,
    proxima_pergunta,
)
from app.domain.repeticao import AssuntoPergunta, assuntos_da_resposta
from app.domain.valores import Capacidade, ModeloAparelho

P = Pendencia


def _ficha_com_usado_pela_metade() -> Ficha:
    """Troca com modelo, capacidade, tela e traseira respondidos: falta a carcaca. A data ja foi
    dada (spec 037: ela vem antes da troca)."""
    return (
        Ficha()
        .com_interesse(
            modelo=ModeloAparelho.de("iPhone 16"),
            capacidade=Capacidade(256),
            sku_estoque_confirmado="IP16-256-WHITE",
        )
        .com(tem_troca=True, data_prevista_compra=date(2026, 12, 20))
        .com_usado(
            modelo=ModeloAparelho.de("iPhone 11"),
            capacidade=Capacidade(128),
            tela_danificada=False,
            traseira_danificada=False,
        )
    )


def test_todas_as_pendencias_perguntaveis_tem_frase_com_uma_pergunta() -> None:
    for p in Pendencia:
        frase = pergunta_da_pendencia(p, formas_aceitas=("Pix", "cartão de crédito"))
        if p in NUNCA_PERGUNTADAS:
            assert frase is None
        else:
            assert frase is not None and frase.count("?") == 1, p


def test_bandeira_nunca() -> None:
    assert frozenset({P.PAGAMENTO_BANDEIRA}) == NUNCA_PERGUNTADAS
    assert pergunta_da_pendencia(P.PAGAMENTO_BANDEIRA) is None


def test_bateria_pergunta_antes_da_dica() -> None:
    assert pergunta_da_pendencia(P.USADO_BATERIA) == (
        "Qual é a saúde da bateria? Você confere em Ajustes > Bateria > Saúde da Bateria."
    )


def test_frases_sao_neutras_sem_senhor_nem_giria() -> None:
    for p in Pendencia:
        frase = pergunta_da_pendencia(p, formas_aceitas=("Pix",)) or ""
        assert "senhor" not in frase.lower() and "tu " not in frase.lower()


@pytest.mark.parametrize(
    ("pendencia", "assunto"),
    [
        (P.APARELHO_CAPACIDADE, AssuntoPergunta.CAPACIDADE),
        (P.ESTOQUE_CONFIRMADO, AssuntoPergunta.COR),
        (P.TEM_TROCA, AssuntoPergunta.TROCA),
        (P.USADO_TELA, AssuntoPergunta.ESTADO_USADO),
        (P.USADO_TRASEIRA, AssuntoPergunta.ESTADO_USADO),
        (P.USADO_CARCACA, AssuntoPergunta.ESTADO_USADO),
        (P.USADO_BATERIA, AssuntoPergunta.ESTADO_USADO),
        (P.DATA_COMPRA, AssuntoPergunta.DATA),
        (P.PAGAMENTO_TIPO, AssuntoPergunta.PAGAMENTO),
        (P.PAGAMENTO_PARCELAS, AssuntoPergunta.PARCELAS),
    ],
)
def test_a_frase_e_reconhecida_como_o_assunto_da_pendencia(
    pendencia: Pendencia, assunto: AssuntoPergunta
) -> None:
    """O assunto da pergunta acrescentada entra em `perguntas_anteriores` (spec 010)."""
    frase = pergunta_da_pendencia(pendencia, formas_aceitas=("Pix", "cartão de crédito"))
    assert frase is not None
    assert assunto in assuntos_da_resposta(frase)


def test_pagamento_formas_aceitas() -> None:
    frase = pergunta_da_pendencia(P.PAGAMENTO_TIPO, formas_aceitas=("Pix", "cartão de crédito"))
    assert frase == "Como prefere pagar: Pix ou cartão de crédito?"
    tres = pergunta_da_pendencia(P.PAGAMENTO_TIPO, formas_aceitas=("Pix", "débito", "crédito"))
    assert tres == "Como prefere pagar: Pix, débito ou crédito?"
    assert "débito" not in (frase or "")


def test_pagamento_com_uma_forma_confirma_e_sem_formas_pergunta_aberto() -> None:
    um = pergunta_da_pendencia(P.PAGAMENTO_TIPO, formas_aceitas=("Pix",))
    assert um == "A loja aceita apenas Pix: tudo bem pagar assim?"
    assert pergunta_da_pendencia(P.PAGAMENTO_TIPO) == "Como prefere pagar?"


def test_proxima_pergunta_e_a_primeira_pendencia_na_ordem() -> None:
    ficha = _ficha_com_usado_pela_metade()
    assert pendencias(ficha)[0] is P.USADO_CARCACA
    assert proxima_pergunta(ficha) == pergunta_da_pendencia(P.USADO_CARCACA)


def test_proxima_pergunta_pula() -> None:
    ficha = _ficha_com_usado_pela_metade()
    assert proxima_pergunta(ficha, pular={P.USADO_CARCACA}) == (
        pergunta_da_pendencia(P.USADO_BATERIA)
    )
    assert proxima_pergunta(ficha, pular={P.USADO_CARCACA, P.USADO_BATERIA}) == (
        pergunta_da_pendencia(P.PAGAMENTO_TIPO)
    )


def test_proxima_pergunta_so_com_a_bandeira_faltando_e_none() -> None:
    ficha = (
        _ficha_com_usado_pela_metade()
        .com_usado(carcaca_marcada=False, bateria_pct=90)
        .com(data_prevista_compra=date(2026, 12, 20))
        .com_pagamento(tipo=TipoPagamento.CREDITO, parcelas=10)
    )
    assert P.PAGAMENTO_BANDEIRA not in pendencias(ficha) or proxima_pergunta(ficha) is None
    assert proxima_pergunta(Ficha(), pular=set(Pendencia) - NUNCA_PERGUNTADAS) is None


def test_proxima_pergunta_com_ficha_completa_e_none() -> None:
    ficha = (
        _ficha_com_usado_pela_metade()
        .com_usado(carcaca_marcada=False, bateria_pct=90)
        .com(data_prevista_compra=date(2026, 12, 20))
        .com_pagamento(tipo=TipoPagamento.PIX)
    )
    assert pendencias(ficha) == []
    assert proxima_pergunta(ficha) is None


def test_proxima_pergunta_usa_as_formas_aceitas() -> None:
    ficha = (
        _ficha_com_usado_pela_metade()
        .com_usado(carcaca_marcada=False, bateria_pct=90)
        .com(data_prevista_compra=date(2026, 12, 20))
    )
    assert proxima_pergunta(ficha, formas_aceitas=("Pix", "débito")) == (
        "Como prefere pagar: Pix ou débito?"
    )


@pytest.mark.parametrize(
    "falas",
    [
        ["obrigado"],
        ["Obrigada!"],
        ["valeu"],
        ["vlw 👍"],
        ["ok, obrigado"],
        ["muito obrigado, até mais"],
        ["tchau"],
        ["Até mais!"],
        ["obrigado, boa noite"],
        ["beleza, valeu"],
        ["oi", "obrigado"],
        # revisao do PR #309: na duvida e despedida (PRD 016, questoes em aberto)
        ["obrigado pela atenção, depois eu volto"],
        ["beleza, obrigado, fico no aguardo"],
        ["obrigado, só isso por enquanto"],
        ["falou, valeu"],
        ["vlw mano"],
        ["brigadão"],
    ],
)
def test_e_despedida(falas: list[str]) -> None:
    assert e_despedida(falas)


@pytest.mark.parametrize(
    "falas",
    [
        [],
        ["boa noite"],
        ["oi"],
        ["obrigado, mas quero ver outro modelo"],
        ["valeu, e o preço do 15?"],
        ["obrigado, qual o endereço da loja"],
        ["quero o iphone 16"],
        ["não"],
        ["obrigado", "e o iphone 15?"],
        [""],
    ],
)
def test_nao_e_despedida(falas: list[str]) -> None:
    assert not e_despedida(falas)


def test_cor_conhecida_ou_tanto_faz_pede_a_opcao() -> None:
    """Revisao do PR #309: com a cor ja dada (ou "tanto faz") falta so escolher novo ou seminovo."""
    from app.domain.preferencia import CampoPreferencia

    base = Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16"), capacidade=Capacidade(128))
    assert pergunta_da_pendencia(Pendencia.ESTOQUE_CONFIRMADO, ficha=base) == "Qual cor prefere?"
    for ficha in (
        base.com_interesse(cor="Preto"),
        base.com_interesse(sem_preferencia=frozenset({CampoPreferencia.COR})),
    ):
        assert (
            pergunta_da_pendencia(Pendencia.ESTOQUE_CONFIRMADO, ficha=ficha)
            == "Qual dessas opções prefere?"
        )
        assert proxima_pergunta(ficha) == "Qual dessas opções prefere?"


def test_frase_da_condicao() -> None:
    """Spec 037: a condicao (novo ou seminovo) tem frase pronta, de uma pergunta so, e e
    reconhecida como o assunto condicao."""
    assert PERGUNTA_CONDICAO == "Prefere o novo ou o seminovo?"
    assert PERGUNTA_CONDICAO.count("?") == 1
    assert assuntos_da_resposta(PERGUNTA_CONDICAO) == (AssuntoPergunta.CONDICAO,)


def test_a_data_vem_antes_da_troca_na_proxima_pergunta() -> None:
    ficha = Ficha().com_interesse(
        modelo=ModeloAparelho.de("iPhone 16"),
        capacidade=Capacidade(128),
        sku_estoque_confirmado="IP16-128-PRETO",
    )
    assert proxima_pergunta(ficha) == "Para quando pensa em comprar?"
    com_data = ficha.com(data_prevista_compra=date(2026, 12, 20))
    assert proxima_pergunta(com_data) == "Vai dar um aparelho usado na troca?"
