from datetime import date, timedelta
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.domain.desconto import (
    AnotarBrinde,
    CobrirComDesconto,
    ConcorrenteAoVendedor,
    DescontoLiberado,
    EstadoDesconto,
    MotivoPassagem,
    NossoJaEMenor,
    PassarAoVendedor,
    PedidoCliente,
    PoliticaDesconto,
    RegraOportunidadeUnica,
    TetoAtingido,
    decidir_concorrente,
    decidir_pedido_desconto,
    desconto_total,
    liberar_proximo,
    negociado_no_teto,
    oportunidade_unica,
)
from app.domain.valores import Dinheiro

HOJE = date(2026, 11, 19)


def din(valor: str | int) -> Dinheiro:
    return Dinheiro.de(valor)


def regra(
    *, ativa: bool = True, dias: int = 14, valor: int = 100, conta_no_teto: bool = False
) -> RegraOportunidadeUnica:
    return RegraOportunidadeUnica(
        ativa=ativa, dias_minimos=dias, valor=din(valor), conta_no_teto=conta_no_teto
    )


# --- politica / degraus -------------------------------------------------


def test_estado_inicial_zerado() -> None:
    assert EstadoDesconto().liberado == Dinheiro.zero()


def test_degraus_teto_100_de_50_em_50() -> None:
    politica = PoliticaDesconto(teto=din(100), degrau=din(50))
    estado = EstadoDesconto()

    r1 = liberar_proximo(politica, estado)
    assert not isinstance(r1, TetoAtingido)
    estado1, total1 = r1
    assert total1 == din(50)
    assert estado1.liberado == din(50)

    r2 = liberar_proximo(politica, estado1)
    assert not isinstance(r2, TetoAtingido)
    estado2, total2 = r2
    assert total2 == din(100)
    assert estado2.liberado == din(100)

    r3 = liberar_proximo(politica, estado2)
    assert r3 == TetoAtingido(total=din(100))


def test_liberar_proximo_nao_muta_estado() -> None:
    politica = PoliticaDesconto(teto=din(100), degrau=din(50))
    estado = EstadoDesconto()
    liberar_proximo(politica, estado)
    assert estado.liberado == Dinheiro.zero()


def test_teto_nao_multiplo_do_degrau_ultimo_degrau_parcial() -> None:
    politica = PoliticaDesconto(teto=din(120), degrau=din(50))
    estado = EstadoDesconto()
    totais = []
    for _ in range(3):
        r = liberar_proximo(politica, estado)
        assert not isinstance(r, TetoAtingido)
        estado, total = r
        totais.append(total)
    assert totais == [din(50), din(100), din(120)]
    assert liberar_proximo(politica, estado) == TetoAtingido(total=din(120))


def test_degrau_maior_que_teto_libera_o_teto() -> None:
    politica = PoliticaDesconto(teto=din(30), degrau=din(50))
    r = liberar_proximo(politica, EstadoDesconto())
    assert not isinstance(r, TetoAtingido)
    assert r[1] == din(30)


def test_teto_zero_ja_atingido() -> None:
    politica = PoliticaDesconto(teto=Dinheiro.zero(), degrau=din(50))
    assert liberar_proximo(politica, EstadoDesconto()) == TetoAtingido(total=Dinheiro.zero())


@pytest.mark.parametrize("degrau", ["0", "-10"])
def test_degrau_deve_ser_positivo(degrau: str) -> None:
    with pytest.raises(ValueError, match="degrau"):
        PoliticaDesconto(teto=din(100), degrau=din(degrau))


def test_teto_nao_pode_ser_negativo() -> None:
    with pytest.raises(ValueError, match="teto"):
        PoliticaDesconto(teto=din("-1"), degrau=din(50))


def test_regra_valida_parametros() -> None:
    with pytest.raises(ValueError, match="dias_minimos"):
        regra(dias=-1)
    with pytest.raises(ValueError, match="valor"):
        RegraOportunidadeUnica(ativa=True, dias_minimos=14, valor=din("-1"))


# --- oportunidade unica -------------------------------------------------


def test_14_dias_exatos_nao_disparam() -> None:
    assert oportunidade_unica(HOJE + timedelta(days=14), HOJE, regra()) is None


def test_15_dias_disparam() -> None:
    assert oportunidade_unica(HOJE + timedelta(days=15), HOJE, regra()) == din(100)


def test_data_passada_ou_hoje_retorna_none() -> None:
    assert oportunidade_unica(HOJE - timedelta(days=1), HOJE, regra()) is None
    assert oportunidade_unica(HOJE, HOJE, regra()) is None
    assert oportunidade_unica(HOJE, HOJE, regra(dias=0)) is None


def test_dias_minimos_zero_dispara_amanha() -> None:
    assert oportunidade_unica(HOJE + timedelta(days=1), HOJE, regra(dias=0)) == din(100)


def test_regra_inativa_retorna_none() -> None:
    assert oportunidade_unica(HOJE + timedelta(days=60), HOJE, regra(ativa=False)) is None


# --- desconto total -----------------------------------------------------


def test_sem_oportunidade_retorna_liberado() -> None:
    politica = PoliticaDesconto(teto=din(100), degrau=din(50))
    assert desconto_total(politica, EstadoDesconto(liberado=din(50)), None, regra()) == din(50)


def test_oportunidade_fora_do_teto_por_default() -> None:
    politica = PoliticaDesconto(teto=din(100), degrau=din(50))
    estado = EstadoDesconto(liberado=din(100))
    assert desconto_total(politica, estado, din(100), regra()) == din(200)


def test_oportunidade_conta_no_teto_limita_soma() -> None:
    politica = PoliticaDesconto(teto=din(100), degrau=din(50))
    r = regra(conta_no_teto=True)
    assert desconto_total(politica, EstadoDesconto(liberado=din(50)), din(100), r) == din(100)
    assert desconto_total(politica, EstadoDesconto(liberado=din(100)), din(100), r) == din(100)
    assert desconto_total(politica, EstadoDesconto(), din(30), r) == din(30)
    assert desconto_total(politica, EstadoDesconto(liberado=din(50)), din(30), r) == din(80)


# --- propriedade --------------------------------------------------------

centavos = st.integers(min_value=0, max_value=10**7)


def din_c(c: int) -> Dinheiro:
    return Dinheiro.de(Decimal(c) / 100)


@given(teto=centavos, degrau=st.integers(min_value=1, max_value=10**7), n=st.integers(0, 50))
def test_nunca_passa_do_teto_e_nao_decresce(teto: int, degrau: int, n: int) -> None:
    politica = PoliticaDesconto(teto=din_c(teto), degrau=din_c(degrau))
    estado = EstadoDesconto()
    anterior = Dinheiro.zero()
    for _ in range(n):
        r = liberar_proximo(politica, estado)
        if isinstance(r, TetoAtingido):
            assert r.total == estado.liberado == politica.teto
            break
        estado, total = r
        assert total >= anterior
        assert total <= politica.teto
        assert estado.liberado == total
        anterior = total


# --- escada de desconto: decidir_pedido_desconto --------------------------


def _pedir_ate_vendedor(
    politica: PoliticaDesconto, pedido: PedidoCliente = PedidoCliente.MAIS_DESCONTO
) -> list[DescontoLiberado | PassarAoVendedor]:
    estado = EstadoDesconto()
    saidas: list[DescontoLiberado | PassarAoVendedor] = []
    for _ in range(3000):
        decisao = decidir_pedido_desconto(politica, estado, pedido)
        saidas.append(decisao)
        if isinstance(decisao, PassarAoVendedor):
            return saidas
        estado = decisao.estado
    raise AssertionError("nunca passou ao vendedor")


def test_escada_50_100_libera_50_depois_100_depois_vendedor() -> None:
    politica = PoliticaDesconto(teto=din(100), degrau=din(50))
    primeiro, segundo, terceiro = _pedir_ate_vendedor(politica)
    assert isinstance(primeiro, DescontoLiberado) and primeiro.total == din(50)
    assert isinstance(segundo, DescontoLiberado) and segundo.total == din(100)
    assert segundo.estado == EstadoDesconto(liberado=din(100))
    assert terceiro == PassarAoVendedor(MotivoPassagem.ACIMA_DO_TETO, din(100))


def test_brinde_anota() -> None:
    politica = PoliticaDesconto(teto=din(100), degrau=din(50))
    for liberado in (0, 50, 100):
        decisao = decidir_pedido_desconto(
            politica, EstadoDesconto(liberado=din(liberado)), PedidoCliente.BRINDE_OU_BENEFICIO
        )
        assert decisao == AnotarBrinde(din(liberado))


def test_desconto_acima_do_teto_continua_passando() -> None:
    politica = PoliticaDesconto(teto=din(100), degrau=din(50))
    decisao = decidir_pedido_desconto(
        politica, EstadoDesconto(liberado=din(100)), PedidoCliente.MAIS_DESCONTO
    )
    assert decisao == PassarAoVendedor(MotivoPassagem.ACIMA_DO_TETO, din(100))


def test_teto_zero_passa_ao_vendedor_no_primeiro_pedido() -> None:
    politica = PoliticaDesconto(teto=Dinheiro.zero(), degrau=din(50))
    decisao = decidir_pedido_desconto(politica, EstadoDesconto(), PedidoCliente.MAIS_DESCONTO)
    assert decisao == PassarAoVendedor(MotivoPassagem.ACIMA_DO_TETO, Dinheiro.zero())


def test_motivos_de_passagem_tem_valor_estavel() -> None:
    assert MotivoPassagem.ACIMA_DO_TETO.value == "acima_do_teto"
    assert MotivoPassagem.BRINDE_OU_BENEFICIO.value == "brinde_ou_beneficio"


@given(teto=st.integers(0, 2000), degrau=st.integers(1, 500))
def test_propriedade_soma_liberada_nunca_passa_do_teto(teto: int, degrau: int) -> None:
    politica = PoliticaDesconto(teto=din(teto), degrau=din(degrau))
    saidas = _pedir_ate_vendedor(politica)
    for s in saidas:
        if isinstance(s, DescontoLiberado):
            assert s.total <= politica.teto
            assert s.estado.liberado == s.total
    assert saidas[-1].liberado == politica.teto  # type: ignore[union-attr]


@given(teto=st.integers(0, 2000), degrau=st.integers(1, 500))
def test_propriedade_pedidos_ate_o_vendedor_e_teto_sobre_degrau_mais_um(
    teto: int, degrau: int
) -> None:
    politica = PoliticaDesconto(teto=din(teto), degrau=din(degrau))
    assert len(_pedir_ate_vendedor(politica)) == -(-teto // degrau) + 1


# --- teto em % do preco (spec 024) ----------------------------------------


def pol_pct(pct: str, *, teto: int = 100, degrau: int = 50) -> PoliticaDesconto:
    return PoliticaDesconto(teto=din(teto), degrau=din(degrau), teto_pct=Decimal(pct))


def _escada(politica: PoliticaDesconto, preco: Dinheiro | None) -> list[Dinheiro]:
    estado = EstadoDesconto()
    totais: list[Dinheiro] = []
    while True:
        r = liberar_proximo(politica, estado, preco)
        if isinstance(r, TetoAtingido):
            return totais
        estado, total = r
        totais.append(total)


def test_teto_percentual_preco_alto_libera_tres_degraus() -> None:
    """Teto 3% de R$ 5.000 = R$ 150: 50, 100, 150 e depois teto atingido."""
    assert _escada(pol_pct("3"), din(5000)) == [din(50), din(100), din(150)]


def test_teto_percentual_preco_baixo_tem_degrau_parcial() -> None:
    """Teto 3% de R$ 2.000 = R$ 60: 50 e 60."""
    assert _escada(pol_pct("3"), din(2000)) == [din(50), din(60)]


def test_teto_para_arredonda_meio_para_cima() -> None:
    # 2,5% de 3,01 = 0,07525 -> 0,08 ; 3% de 1.000,50 = 30,015 -> 30,02
    assert pol_pct("3").teto_para(din("1000.50")) == din("30.02")


def test_sem_pct_vale_teto_em_reais() -> None:
    politica = PoliticaDesconto(teto=din(100), degrau=din(50))
    assert politica.teto_para(din(5000)) == din(100)
    assert politica.teto_para(None) == din(100)
    assert _escada(politica, din(5000)) == [din(50), din(100)]


def test_pct_sem_preco_cai_no_teto_em_reais() -> None:
    assert pol_pct("3", teto=100).teto_para(None) == din(100)
    assert _escada(pol_pct("3", teto=100), None) == [din(50), din(100)]


@pytest.mark.parametrize("pct", ["0", "-1", "100.01", "150"])
def test_teto_pct_invalido_e_rejeitado(pct: str) -> None:
    with pytest.raises(ValueError, match="teto_pct"):
        pol_pct(pct)


def test_teto_pct_100_e_valido() -> None:
    assert pol_pct("100").teto_para(din(800)) == din(800)


def test_decidir_pedido_desconto_usa_o_preco() -> None:
    politica = pol_pct("3")
    estado = EstadoDesconto(liberado=din(150))
    resultado = decidir_pedido_desconto(politica, estado, PedidoCliente.MAIS_DESCONTO, din(5000))
    assert resultado == PassarAoVendedor(MotivoPassagem.ACIMA_DO_TETO, din(150))
    # com o preco menor o teto e 60: ja passou
    estado2 = EstadoDesconto(liberado=din(50))
    r2 = decidir_pedido_desconto(politica, estado2, PedidoCliente.MAIS_DESCONTO, din(2000))
    assert isinstance(r2, DescontoLiberado)
    assert r2.total == din(60)


# --- decisao do concorrente -------------------------------------------------


def test_concorrente_mais_caro_que_o_nosso() -> None:
    """Regressao rodada 4 (2026-12-09): nosso R$ 3.600 x loja R$ 4.999 nao pede desconto."""
    r = decidir_concorrente(din(3600), din(4999), pol_pct("3"), EstadoDesconto())
    assert r == NossoJaEMenor(nosso=din(3600))


def test_concorrente_preco_igual_nosso_ja_e_menor_ou_igual() -> None:
    r = decidir_concorrente(din(3600), din(3600), pol_pct("3"), EstadoDesconto())
    assert isinstance(r, NossoJaEMenor)


def test_concorrente_cobre_com_desconto_no_segundo_degrau() -> None:
    r = decidir_concorrente(din(5000), din(4900), pol_pct("3"), EstadoDesconto())
    assert r == CobrirComDesconto(
        estado=EstadoDesconto(liberado=din(100)), total=din(100), cobre=True
    )


def test_concorrente_cobre_parte_e_chama_vendedor_no_teto() -> None:
    r = decidir_concorrente(din(5000), din(4500), pol_pct("3"), EstadoDesconto())
    assert r == CobrirComDesconto(
        estado=EstadoDesconto(liberado=din(150)), total=din(150), cobre=False
    )


def test_concorrente_valor_suspeito_abaixo_de_metade() -> None:
    r = decidir_concorrente(din(5000), din(2000), pol_pct("3"), EstadoDesconto())
    assert r == ConcorrenteAoVendedor(motivo="valor_suspeito")


def test_concorrente_exatamente_metade_nao_e_suspeito() -> None:
    r = decidir_concorrente(din(5000), din(2500), pol_pct("3"), EstadoDesconto())
    assert isinstance(r, CobrirComDesconto)
    assert r.cobre is False


def test_concorrente_parte_do_que_ja_foi_liberado() -> None:
    estado = EstadoDesconto(liberado=din(100))
    r = decidir_concorrente(din(5000), din(4850), pol_pct("3"), estado)
    assert r == CobrirComDesconto(
        estado=EstadoDesconto(liberado=din(150)), total=din(150), cobre=True
    )


def test_concorrente_ja_coberto_pelo_liberado_nao_libera_mais() -> None:
    estado = EstadoDesconto(liberado=din(100))
    r = decidir_concorrente(din(5000), din(4900), pol_pct("3"), estado)
    assert r == CobrirComDesconto(estado=estado, total=din(100), cobre=True)


def test_concorrente_teto_ja_atingido_vai_ao_vendedor() -> None:
    estado = EstadoDesconto(liberado=din(150))
    r = decidir_concorrente(din(5000), din(4500), pol_pct("3"), estado)
    assert r == ConcorrenteAoVendedor(motivo="acima_do_teto")


def test_concorrente_com_teto_em_reais() -> None:
    politica = PoliticaDesconto(teto=din(100), degrau=din(50))
    r = decidir_concorrente(din(5000), din(4800), politica, EstadoDesconto())
    assert r == CobrirComDesconto(
        estado=EstadoDesconto(liberado=din(100)), total=din(100), cobre=False
    )


def test_oportunidade_conta_no_teto_percentual_do_preco() -> None:
    """Spec 024: com teto em % a soma e limitada ao teto do preco do aparelho (3% de 5.000 = 150),
    nao ao teto em reais."""
    politica = PoliticaDesconto(teto=din(100), degrau=din(50), teto_pct=Decimal("3"))
    r = regra(conta_no_teto=True)
    estado = EstadoDesconto(liberado=din(100))
    assert desconto_total(politica, estado, din(100), r, preco=din(5000)) == din(150)
    assert desconto_total(politica, estado, din(100), r) == din(100)


def test_desconto_negociado_nunca_passa_do_teto_do_aparelho_da_proposta() -> None:
    """Revisao do PR #410 (2026-12-11): R$ 150 liberados num aparelho de R$ 5.000 (teto 3%) e o
    cliente troca para um de R$ 1.999: a proposta aplicava os R$ 150 (7,5%). O negociado fica
    limitado ao teto do aparelho da proposta (3% de 1.999 = 59,97)."""
    politica = PoliticaDesconto(teto=din(100), degrau=din(50), teto_pct=Decimal("3"))
    estado = EstadoDesconto(liberado=din(150))
    assert desconto_total(politica, estado, None, regra(), preco=din(1999)) == Dinheiro.de("59.97")
    assert negociado_no_teto(politica, estado, din(1999)) == Dinheiro.de("59.97")
    assert negociado_no_teto(politica, estado, din(5000)) == din(150)
