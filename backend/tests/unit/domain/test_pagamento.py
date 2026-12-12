from decimal import Decimal

import pytest

from app.domain.pagamento import (
    DEBITO,
    AvisoProposta,
    Credito,
    Debito,
    DescontoDebitoInvalido,
    DescontoPixNenhum,
    DescontoPixPercentual,
    DescontoPixValor,
    EntradaDoMistoInvalida,
    EntradaMaisCredito,
    EntradaNaoAceita,
    PagamentoError,
    ParcelaAte,
    ParcelasAcimaDoMaximo,
    ParcelasInvalidas,
    PixDinheiro,
    RegraDebito,
    RegrasPreco,
    SemJurosAcimaDoMaximo,
    TabelaTaxas,
    TaxaNaoCadastrada,
    ValorNegociado,
    calcular_pagamento,
    entrada_do_misto,
    parcela_ate,
    simular_opcoes,
    valor_negociado,
)
from app.domain.valores import Bandeira, Dinheiro

MASTER = {
    1: "3.44", 2: "4.65", 3: "5.44", 4: "6.36", 5: "7.15", 6: "7.99",
    7: "9.33", 8: "9.34", 9: "9.58", 10: "9.59", 11: "10.53", 12: "10.54",
    13: "12.69", 14: "13.44", 15: "14.19", 16: "14.94", 17: "15.03", 18: "15.04",
}  # fmt: skip


def tabela() -> TabelaTaxas:
    taxas: dict[tuple[int | str, Bandeira], Decimal | None] = {
        (n, Bandeira.MASTERCARD): Decimal(t) for n, t in MASTER.items()
    }
    taxas[(DEBITO, Bandeira.MASTERCARD)] = Decimal("1.99")
    taxas[(DEBITO, Bandeira.VISA)] = Decimal("1.89")
    taxas[(12, Bandeira.VISA)] = Decimal("11.00")
    taxas[(12, Bandeira.ELO)] = None  # "igual" -> Mastercard
    return TabelaTaxas(taxas)  # type: ignore[arg-type]


def regras(**kw: object) -> RegrasPreco:
    base: dict[str, object] = {
        "max_parcelas": 18,
        "repassa_taxa": True,
        "desconto_pix": DescontoPixNenhum(),
        "aceita_entrada_mais_cartao": True,
    }
    base.update(kw)
    return RegrasPreco(**base)  # type: ignore[arg-type]


def d(v: str | int) -> Dinheiro:
    return Dinheiro.de(v)


Z = Dinheiro.zero()


def test_exemplo_oficial_12x_mastercard() -> None:
    p = calcular_pagamento(d(4830), Z, Z, Credito(12, Bandeira.MASTERCARD), regras(), tabela())
    assert p.valor_parcela == d("444.92")
    assert p.parcelas == 12
    assert p.base == d(4830)
    assert p.taxa_aplicada_pct == Decimal("10.54")
    assert p.total_pago == d("444.92") * 12
    assert p.aviso is None


def test_base_desconta_desconto_e_troca() -> None:
    p = calcular_pagamento(
        d(5000), d(100), d(70), Credito(1, Bandeira.MASTERCARD), regras(), tabela()
    )
    assert p.base == d(4830)
    assert p.valor_parcela == d("4996.15")  # 4830 * 1.0344


def test_parcelas_acima_do_maximo() -> None:
    with pytest.raises(ParcelasAcimaDoMaximo):
        calcular_pagamento(
            d(1000), Z, Z, Credito(13, Bandeira.MASTERCARD), regras(max_parcelas=12), tabela()
        )


@pytest.mark.parametrize("n", [0, -1, 22])
def test_parcelas_invalidas(n: int) -> None:
    with pytest.raises(ParcelasInvalidas):
        calcular_pagamento(
            d(1000), Z, Z, Credito(n, Bandeira.MASTERCARD), regras(max_parcelas=30), tabela()
        )


def test_sem_repasse_parcela_e_valor_dividido() -> None:
    p = calcular_pagamento(
        d(4830), Z, Z, Credito(12, Bandeira.MASTERCARD), regras(repassa_taxa=False), tabela()
    )
    assert p.valor_parcela == d("402.50")
    assert p.taxa_aplicada_pct == Decimal(0)
    assert p.total_pago == d(4830)


def test_sem_repasse_debito_nao_cobra_taxa() -> None:
    p = calcular_pagamento(
        d(1000), Z, Z, Debito(Bandeira.MASTERCARD), regras(repassa_taxa=False), tabela()
    )
    assert p.total_pago == d(1000)


def test_entrada_mais_cartao_aceita() -> None:
    forma = EntradaMaisCredito(d(1000), 10, Bandeira.MASTERCARD)
    p = calcular_pagamento(d(5000), Z, d(500), forma, regras(), tabela())
    assert p.entrada == d(1000)
    assert p.base == d(3500)
    assert p.parcelas == 10
    assert p.valor_parcela == d("383.57")  # 3500 * 1.0959 / 10
    assert p.total_pago == d(1000) + p.valor_parcela * 10


def test_entrada_mais_cartao_recusada() -> None:
    forma = EntradaMaisCredito(d(1000), 10, Bandeira.MASTERCARD)
    with pytest.raises(EntradaNaoAceita):
        calcular_pagamento(d(5000), Z, Z, forma, regras(aceita_entrada_mais_cartao=False), tabela())


def test_bandeira_igual_usa_mastercard() -> None:
    p = calcular_pagamento(d(4830), Z, Z, Credito(12, Bandeira.ELO), regras(), tabela())
    assert p.valor_parcela == d("444.92")
    # ausencia total da bandeira tambem e "igual"
    p2 = calcular_pagamento(d(4830), Z, Z, Credito(12, Bandeira.AMEX), regras(), tabela())
    assert p2.valor_parcela == d("444.92")


def test_bandeira_com_taxa_propria() -> None:
    assert tabela().taxa(12, Bandeira.VISA) == Decimal("11.00")


def test_taxa_nao_cadastrada() -> None:
    with pytest.raises(TaxaNaoCadastrada):
        tabela().taxa(19, Bandeira.MASTERCARD)
    with pytest.raises(TaxaNaoCadastrada):
        TabelaTaxas({}).taxa(DEBITO, Bandeira.VISA)


def test_erros_tem_base_comum() -> None:
    for erro in (ParcelasAcimaDoMaximo, EntradaNaoAceita, TaxaNaoCadastrada, ParcelasInvalidas):
        assert issubclass(erro, PagamentoError)


def test_troca_maior_que_o_preco() -> None:
    p = calcular_pagamento(
        d(3000), Z, d(4000), Credito(12, Bandeira.MASTERCARD), regras(), tabela()
    )
    assert p.base == Z
    assert p.valor_parcela == Z
    assert p.total_pago == Z
    assert p.aviso is AvisoProposta.TROCA_COBRE_O_VALOR


def test_pix_sem_desconto_e_o_proprio_preco() -> None:
    p = calcular_pagamento(d(4830), Z, Z, PixDinheiro(), regras(), tabela())
    assert p.total_pago == d(4830)
    assert p.parcelas == 1
    assert p.valor_parcela == d(4830)
    assert p.taxa_aplicada_pct == Decimal(0)


def test_pix_com_desconto_percentual() -> None:
    r = regras(desconto_pix=DescontoPixPercentual(Decimal(5)))
    p = calcular_pagamento(d(4830), Z, Z, PixDinheiro(), r, tabela())
    assert p.base == d(4830)
    assert p.total_pago == d("4588.50")


def test_pix_com_desconto_em_valor() -> None:
    r = regras(desconto_pix=DescontoPixValor(d(150)))
    p = calcular_pagamento(d(4830), Z, Z, PixDinheiro(), r, tabela())
    assert p.total_pago == d(4680)


def test_pix_desconto_em_valor_nao_deixa_negativo() -> None:
    r = regras(desconto_pix=DescontoPixValor(d(150)))
    p = calcular_pagamento(d(100), Z, Z, PixDinheiro(), r, tabela())
    assert p.total_pago == Z


def test_desconto_pix_nao_vale_no_cartao() -> None:
    r = regras(desconto_pix=DescontoPixPercentual(Decimal(5)))
    p = calcular_pagamento(d(1000), Z, Z, Credito(1, Bandeira.MASTERCARD), r, tabela())
    assert p.valor_parcela == d("1034.40")


def test_debito_usa_taxa_de_debito() -> None:
    p = calcular_pagamento(d(1000), Z, Z, Debito(Bandeira.MASTERCARD), regras(), tabela())
    assert p.parcelas == 1
    assert p.taxa_aplicada_pct == Decimal("1.99")
    assert p.total_pago == d("1019.90")
    p2 = calcular_pagamento(d(1000), Z, Z, Debito(Bandeira.VISA), regras(), tabela())
    assert p2.total_pago == d("1018.90")


def test_simular_opcoes_max_18() -> None:
    ops = simular_opcoes(d(4830), Z, Z, regras(max_parcelas=18), tabela(), Bandeira.MASTERCARD)
    assert [(type(o.forma).__name__, o.parcelas) for o in ops] == [
        ("PixDinheiro", 1),
        ("Credito", 1),
        ("Credito", 10),
        ("Credito", 12),
        ("Credito", 18),
    ]
    assert ops[3].valor_parcela == d("444.92")


def test_simular_opcoes_max_10_sem_duplicata() -> None:
    ops = simular_opcoes(d(4830), Z, Z, regras(max_parcelas=10), tabela())
    assert [o.parcelas for o in ops] == [1, 1, 10]
    assert isinstance(ops[0].forma, PixDinheiro)
    assert all(o.parcelas <= 10 for o in ops)


def test_simular_opcoes_max_12_sem_duplicata() -> None:
    ops = simular_opcoes(d(4830), Z, Z, regras(max_parcelas=12), tabela())
    assert [o.parcelas for o in ops] == [1, 1, 10, 12]


def test_simular_opcoes_bandeira() -> None:
    ops = simular_opcoes(d(4830), Z, Z, regras(), tabela(), Bandeira.VISA)
    doze = next(o for o in ops if o.parcelas == 12)
    assert doze.taxa_aplicada_pct == Decimal("11.00")


# --- maior taxa, bandeira opcional e parcela "ate" (spec 010) ---


def test_maior_taxa_entre_bandeiras() -> None:
    taxas = TabelaTaxas(
        {
            (12, Bandeira.VISA): Decimal("12"),
            (12, Bandeira.MASTERCARD): Decimal("10"),
            (12, Bandeira.ELO): None,
        }
    )
    assert taxas.maior_taxa(12) == Decimal("12")


def test_maior_taxa_ausente_usa_a_referencia_mastercard() -> None:
    taxas = TabelaTaxas({(12, Bandeira.MASTERCARD): Decimal("10"), (12, Bandeira.ELO): None})
    assert taxas.maior_taxa(12) == Decimal("10")


def test_maior_taxa_sem_nenhuma_referencia() -> None:
    with pytest.raises(TaxaNaoCadastrada):
        TabelaTaxas({(12, Bandeira.VISA): Decimal("12")}).maior_taxa(12)
    with pytest.raises(TaxaNaoCadastrada):
        tabela().maior_taxa(19)


def test_maior_taxa_do_debito() -> None:
    assert tabela().maior_taxa(DEBITO) == Decimal("1.99")


def test_credito_sem_bandeira_usa_maior_taxa() -> None:
    # 12x: Visa 11.00 e a maior (Mastercard 10.54)
    p = calcular_pagamento(d(4830), Z, Z, Credito(12), regras(), tabela())
    assert p.taxa_aplicada_pct == Decimal("11.00")
    com_visa = calcular_pagamento(d(4830), Z, Z, Credito(12, Bandeira.VISA), regras(), tabela())
    assert (p.taxa_aplicada_pct, p.valor_parcela) == (
        com_visa.taxa_aplicada_pct,
        com_visa.valor_parcela,
    )
    mastercard = calcular_pagamento(
        d(4830), Z, Z, Credito(12, Bandeira.MASTERCARD), regras(), tabela()
    )
    assert mastercard.taxa_aplicada_pct == Decimal("10.54")  # com bandeira, igual a hoje


def test_debito_e_entrada_sem_bandeira_usam_maior_taxa() -> None:
    deb = calcular_pagamento(d(1000), Z, Z, Debito(), regras(), tabela())
    assert deb.taxa_aplicada_pct == Decimal("1.99")
    ent = calcular_pagamento(d(5000), Z, Z, EntradaMaisCredito(d(1000), 12), regras(), tabela())
    assert ent.taxa_aplicada_pct == Decimal("11.00")


def test_simular_opcoes_sem_bandeira_usa_maior_taxa() -> None:
    ops = simular_opcoes(d(4830), Z, Z, regras(), tabela())
    doze = next(o for o in ops if o.parcelas == 12)
    assert doze.taxa_aplicada_pct == Decimal("11.00")


def test_parcela_ate_maximo_da_loja() -> None:
    res = parcela_ate(d(4830), regras(max_parcelas=18), tabela())
    assert res == ParcelaAte(18, d("308.69"), False)  # maior taxa do 18x: 15.04


def test_parcela_ate_pedido_invalido() -> None:
    with pytest.raises(ParcelasInvalidas):
        parcela_ate(d(4830), regras(), tabela(), parcelas=0)


def test_parcela_ate_numero_pedido() -> None:
    res = parcela_ate(d(4830), regras(), tabela(), parcelas=12)
    assert res is not None
    assert (res.parcelas, res.limitada_ao_maximo) == (12, False)
    assert res.valor_parcela == d("446.78")  # maior taxa do 12x: 11.00 (Visa)


def test_parcela_ate_acima_do_maximo_limita() -> None:
    res = parcela_ate(d(4830), regras(max_parcelas=18), tabela(), parcelas=24)
    assert res is not None
    assert (res.parcelas, res.limitada_ao_maximo) == (18, True)


def test_parcela_ate_sem_repasse_divide_a_base() -> None:
    res = parcela_ate(d(1200), regras(repassa_taxa=False), tabela(), parcelas=12)
    assert res is not None
    assert res.valor_parcela == d(100)


def test_parcela_ate_loja_sem_parcelamento() -> None:
    assert parcela_ate(d(4830), regras(max_parcelas=1), tabela()) is None
    assert parcela_ate(d(4830), regras(max_parcelas=1), tabela(), parcelas=10) is None


def test_parcela_ate_sem_taxa_cadastrada() -> None:
    assert parcela_ate(d(4830), regras(max_parcelas=21), tabela()) is None  # 19..21 sem taxa


# --- regra do debito (spec 011, T3) -----------------------------------------------------------


def test_debito_regra_padrao_e_com_taxa() -> None:
    r = regras()
    assert r.regra_debito is RegraDebito.COM_TAXA
    assert r.desconto_debito_pct == Decimal(0)


def test_debito_regra_padrao_igual_ao_de_hoje() -> None:
    """Regressao: sem os campos novos, o debito sai como antes (taxa do debito repassada)."""
    p = calcular_pagamento(d(1000), Z, Z, Debito(Bandeira.MASTERCARD), regras(), tabela())
    assert p.total_pago == d("1019.90")
    assert p.taxa_aplicada_pct == Decimal("1.99")
    explicita = regras(regra_debito=RegraDebito.COM_TAXA)
    p2 = calcular_pagamento(d(1000), Z, Z, Debito(Bandeira.MASTERCARD), explicita, tabela())
    assert p2 == p


def test_debito_com_taxa_sem_repasse_nao_cobra_taxa() -> None:
    p = calcular_pagamento(
        d(1000),
        Z,
        Z,
        Debito(Bandeira.MASTERCARD),
        regras(repassa_taxa=False, regra_debito=RegraDebito.COM_TAXA),
        tabela(),
    )
    assert p.total_pago == d(1000)


def test_debito_normal_ignora_a_taxa_mesmo_repassando() -> None:
    p = calcular_pagamento(
        d(4000),
        Z,
        Z,
        Debito(),
        regras(repassa_taxa=True, regra_debito=RegraDebito.NORMAL),
        tabela(),
    )
    assert p.total_pago == d(4000)
    assert p.valor_parcela == d(4000)
    assert p.parcelas == 1
    assert p.taxa_aplicada_pct == Decimal(0)


def test_debito_normal_nao_exige_taxa_cadastrada() -> None:
    p = calcular_pagamento(
        d(1000),
        Z,
        Z,
        Debito(),
        regras(regra_debito=RegraDebito.NORMAL),
        TabelaTaxas({}),
    )
    assert p.total_pago == d(1000)


def test_debito_com_desconto_de_3_por_cento() -> None:
    r = regras(regra_debito=RegraDebito.DESCONTO, desconto_debito_pct=Decimal(3))
    p = calcular_pagamento(d(4000), Z, Z, Debito(), r, tabela())
    assert p.total_pago == d("3880.00")
    assert p.valor_parcela == d("3880.00")
    assert p.parcelas == 1
    assert p.taxa_aplicada_pct == Decimal(0)


def test_debito_com_desconto_vale_com_ou_sem_repasse_de_taxa() -> None:
    for repassa in (True, False):
        r = regras(
            repassa_taxa=repassa,
            regra_debito=RegraDebito.DESCONTO,
            desconto_debito_pct=Decimal(3),
        )
        p = calcular_pagamento(d(4000), Z, Z, Debito(Bandeira.VISA), r, tabela())
        assert p.total_pago == d("3880.00")


def test_debito_com_desconto_incide_sobre_a_base_depois_do_desconto_e_da_troca() -> None:
    r = regras(regra_debito=RegraDebito.DESCONTO, desconto_debito_pct=Decimal(5))
    p = calcular_pagamento(d(5000), d(100), d(900), Debito(), r, tabela())
    assert p.base == d(4000)
    assert p.total_pago == d("3800.00")


def test_debito_com_desconto_arredonda_half_up() -> None:
    r = regras(regra_debito=RegraDebito.DESCONTO, desconto_debito_pct=Decimal("2.5"))
    # 1000.10 * 0.975 = 975.0975 -> 975,10 ; 999.98 * 0.975 = 974.9805 -> 974,98
    p = calcular_pagamento(d("1000.10"), Z, Z, Debito(), r, tabela())
    assert p.total_pago == d("975.10")
    # 0.10 * 0.95 = 0.095 -> 0,10 (half up)
    r2 = regras(regra_debito=RegraDebito.DESCONTO, desconto_debito_pct=Decimal(5))
    p2 = calcular_pagamento(d("0.10"), Z, Z, Debito(), r2, tabela())
    assert p2.total_pago == d("0.10")


@pytest.mark.parametrize("pct", ["0", "-1", "100", "101"])
def test_desconto_do_debito_fora_do_intervalo_e_recusado(pct: str) -> None:
    with pytest.raises(DescontoDebitoInvalido):
        regras(regra_debito=RegraDebito.DESCONTO, desconto_debito_pct=Decimal(pct))


@pytest.mark.parametrize("regra", [RegraDebito.NORMAL, RegraDebito.COM_TAXA])
def test_percentual_do_debito_so_vale_com_a_regra_desconto(regra: RegraDebito) -> None:
    with pytest.raises(DescontoDebitoInvalido):
        regras(regra_debito=regra, desconto_debito_pct=Decimal(3))


def test_erro_do_desconto_do_debito_e_de_dominio() -> None:
    assert issubclass(DescontoDebitoInvalido, PagamentoError)


# --- parcelas sem juros ate N ---------------------------------------------------------------


def test_sem_juros_ate_padrao_e_1_e_nao_muda_nada() -> None:
    assert regras().sem_juros_ate == 1
    p = calcular_pagamento(d(4830), Z, Z, Credito(2, Bandeira.MASTERCARD), regras(), tabela())
    assert p.taxa_aplicada_pct == Decimal("4.65")


def test_sem_juros_ate_3_parcela_3x_sem_taxa() -> None:
    p = calcular_pagamento(
        d(3950), Z, Z, Credito(3, Bandeira.MASTERCARD), regras(sem_juros_ate=3), tabela()
    )
    assert p.valor_parcela == d("1316.67")
    assert p.taxa_aplicada_pct == Decimal(0)
    assert p.parcelas == 3


@pytest.mark.parametrize("n", [1, 2, 3])
def test_sem_juros_ate_3_vale_para_cada_parcela_ate_3(n: int) -> None:
    p = calcular_pagamento(
        d(3950), Z, Z, Credito(n, Bandeira.MASTERCARD), regras(sem_juros_ate=3), tabela()
    )
    assert p.taxa_aplicada_pct == Decimal(0)
    assert p.valor_parcela == Dinheiro(Decimal(3950) / n)


def test_sem_juros_ate_3_4x_usa_a_taxa_de_4x() -> None:
    p = calcular_pagamento(
        d(3950), Z, Z, Credito(4, Bandeira.MASTERCARD), regras(sem_juros_ate=3), tabela()
    )
    assert p.taxa_aplicada_pct == Decimal("6.36")
    assert p.valor_parcela == d("1050.31")  # 3950 * 1.0636 / 4


def test_sem_juros_ate_sem_bandeira_tambem_zera_a_taxa() -> None:
    p = calcular_pagamento(d(3950), Z, Z, Credito(3), regras(sem_juros_ate=3), tabela())
    assert p.taxa_aplicada_pct == Decimal(0)


def test_sem_juros_ate_vale_na_entrada_mais_credito() -> None:
    forma = EntradaMaisCredito(d(1000), 3, Bandeira.MASTERCARD)
    p = calcular_pagamento(d(4000), Z, Z, forma, regras(sem_juros_ate=3), tabela())
    assert p.base == d(3000)
    assert p.valor_parcela == d(1000)
    assert p.total_pago == d(4000)


def test_sem_juros_ate_nao_mexe_no_debito_com_taxa() -> None:
    p = calcular_pagamento(
        d(1000), Z, Z, Debito(Bandeira.MASTERCARD), regras(sem_juros_ate=3), tabela()
    )
    assert p.taxa_aplicada_pct == Decimal("1.99")


def test_sem_juros_ate_sem_repasse_nao_muda_nada() -> None:
    p = calcular_pagamento(
        d(4830),
        Z,
        Z,
        Credito(12, Bandeira.MASTERCARD),
        regras(repassa_taxa=False, sem_juros_ate=3),
        tabela(),
    )
    assert p.valor_parcela == d("402.50")


def test_sem_juros_ate_na_parcela_ate_e_na_simulacao() -> None:
    r = regras(sem_juros_ate=3)
    assert parcela_ate(d(3950), r, tabela(), 3) == ParcelaAte(3, d("1316.67"), False)
    assert parcela_ate(d(3950), r, tabela(), 4) == ParcelaAte(4, d("1050.31"), False)
    por_parcelas = {
        p.parcelas: p
        for p in simular_opcoes(d(3950), Z, Z, regras(max_parcelas=3, sem_juros_ate=3), tabela())
    }
    assert por_parcelas[3].taxa_aplicada_pct == Decimal(0)


@pytest.mark.parametrize("n", [0, -1, 13])
def test_sem_juros_ate_fora_de_1_ate_o_maximo_e_recusado(n: int) -> None:
    with pytest.raises(ValueError):
        regras(max_parcelas=12, sem_juros_ate=n)


def test_sem_juros_ate_no_maximo_e_aceito() -> None:
    assert regras(max_parcelas=12, sem_juros_ate=12).sem_juros_ate == 12


def test_erro_do_sem_juros_e_de_dominio() -> None:
    assert issubclass(SemJurosAcimaDoMaximo, PagamentoError)
    assert issubclass(SemJurosAcimaDoMaximo, ValueError)


# --- entrada do pagamento misto ---------------------------------------------------------------


def test_entrada_do_misto_metade() -> None:
    assert entrada_do_misto(d(4000), pct=50) == d("2000.00")


def test_entrada_do_misto_por_valor() -> None:
    assert entrada_do_misto(d(4000), valor=d(1000)) == d("1000.00")


def test_entrada_do_misto_valor_acima_do_preco_fica_no_preco() -> None:
    assert entrada_do_misto(d(4000), valor=d(5000)) == d("4000.00")


def test_entrada_do_misto_pct_acima_de_100_fica_no_preco() -> None:
    assert entrada_do_misto(d(4000), pct=150) == d("4000.00")


def test_entrada_do_misto_negativa_fica_em_zero() -> None:
    assert entrada_do_misto(d(4000), valor=d(-10)) == Z
    assert entrada_do_misto(d(4000), pct=-5) == Z


def test_entrada_do_misto_arredonda_half_up() -> None:
    # 1000.01 * 50% = 500.005 -> 500,01
    assert entrada_do_misto(d("1000.01"), pct=50) == d("500.01")


def test_entrada_do_misto_nao_aplica_desconto_do_pix() -> None:
    """A entrada no Pix do misto e metade do preco cheio, sem o desconto do Pix."""
    entrada = entrada_do_misto(d(4000), pct=50)
    assert entrada == d(2000)
    r = regras(desconto_pix=DescontoPixPercentual(Decimal(5)))
    p = calcular_pagamento(
        d(4000), Z, Z, EntradaMaisCredito(entrada, 10, Bandeira.MASTERCARD), r, tabela()
    )
    assert p.entrada == d(2000)
    assert p.base == d(2000)


def test_entrada_do_misto_exige_um_criterio() -> None:
    with pytest.raises(EntradaDoMistoInvalida):
        entrada_do_misto(d(4000))


def test_entrada_do_misto_recusa_os_dois_criterios() -> None:
    with pytest.raises(EntradaDoMistoInvalida):
        entrada_do_misto(d(4000), pct=50, valor=d(1000))


def test_erro_da_entrada_do_misto_e_de_dominio() -> None:
    assert issubclass(EntradaDoMistoInvalida, PagamentoError)


def test_valor_negociado_com_desconto_e_troca() -> None:
    """Spec 029: preco R$ 4.000, desconto R$ 200 e troca R$ 1.500."""
    r, t = regras(), tabela()
    v = valor_negociado(d(4000), d(200), d(1500), r, t, 12)
    pix = calcular_pagamento(d(4000), d(200), d(1500), PixDinheiro(), r, t)
    assert isinstance(v, ValorNegociado)
    assert v.a_vista == pix.total_pago == d(2300)
    assert v.parcelas == 12
    # parcela da simulacao com a maior taxa (sem bandeira)
    cred = calcular_pagamento(d(4000), d(200), d(1500), Credito(12), r, t)
    assert v.valor_parcela == cred.valor_parcela
    assert v.troca_cobre is False


def test_valor_negociado_a_vista_inclui_desconto_do_pix() -> None:
    r = regras(desconto_pix=DescontoPixPercentual(Decimal(5)))
    v = valor_negociado(d(4000), d(200), d(1500), r, tabela(), 12)
    assert v.a_vista == d("2185.00")  # 2300 - 5%


def test_valor_negociado_respeita_parcelas_max() -> None:
    r, t = regras(max_parcelas=10), tabela()
    v = valor_negociado(d(4000), Z, Z, r, t, 18)
    assert v.parcelas == 10  # limitado ao maximo da loja
    v6 = valor_negociado(d(4000), Z, Z, r, t, 6)
    assert v6.parcelas == 6
    assert v6.valor_parcela == calcular_pagamento(d(4000), Z, Z, Credito(6), r, t).valor_parcela


def test_valor_negociado_loja_que_nao_parcela() -> None:
    v = valor_negociado(d(4000), Z, Z, regras(max_parcelas=1), tabela(), 12)
    assert v.parcelas == 1
    assert (
        v.valor_parcela
        == calcular_pagamento(
            d(4000), Z, Z, Credito(1), regras(max_parcelas=1), tabela()
        ).valor_parcela
    )


@pytest.mark.parametrize("troca", ["3800", "4500"])
def test_valor_negociado_troca_cobre(troca: str) -> None:
    """Troca >= preco - desconto: nada a pagar."""
    v = valor_negociado(d(4000), d(200), d(troca), regras(), tabela(), 12)
    assert v.troca_cobre is True
    assert v.a_vista == Z
    assert v.valor_parcela == Z


def test_valor_negociado_troca_por_pouco_nao_cobre() -> None:
    v = valor_negociado(d(4000), d(200), d("3799.99"), regras(), tabela(), 12)
    assert v.troca_cobre is False
    assert v.a_vista == d("0.01")
