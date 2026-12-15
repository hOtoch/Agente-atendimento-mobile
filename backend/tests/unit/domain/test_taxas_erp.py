"""Taxas da maquininha a partir das formas de pagamento do ERP (spec 038, PRD 038)."""

from decimal import Decimal

from app.domain.pagamento import DEBITO, TabelaTaxas
from app.domain.taxas_erp import FormaPagamentoErp, TaxasDoErp, montar_taxas_erp
from app.domain.valores import Bandeira


def D(texto: str) -> Decimal:  # noqa: N802
    return Decimal(texto)


def forma(
    nome: str, taxas: dict[int, str] | None = None, *, ativa: bool = True
) -> FormaPagamentoErp:
    pares = tuple((p, D(v)) for p, v in (taxas or {}).items())
    return FormaPagamentoErp(nome=nome, ativa=ativa, taxas=pares)


def tabela(resultado: TaxasDoErp) -> TabelaTaxas:
    assert resultado.tabela is not None
    return resultado.tabela


def test_credito_generico_vale_para_todas_as_bandeiras() -> None:
    r = montar_taxas_erp([forma("Cartão de crédito", {1: "3.5", 12: "12.9"})])
    t = tabela(r)
    for b in Bandeira:
        assert t.taxas[(1, b)] == D("3.5")
        assert t.taxas[(12, b)] == D("12.9")


def test_bandeira_no_nome_so_vale_para_ela_e_as_outras_usam_a_maior() -> None:
    r = montar_taxas_erp(
        [
            forma("Crédito Visa", {12: "11"}),
            forma("Crédito Master", {12: "10.5"}),
        ]
    )
    t = tabela(r)
    assert t.taxas[(12, Bandeira.VISA)] == D("11")
    assert t.taxas[(12, Bandeira.MASTERCARD)] == D("10.5")
    assert t.maior_taxa(12) == D("11")


def test_generica_mais_especifica() -> None:
    r = montar_taxas_erp(
        [
            forma("Crédito", {12: "12"}),
            forma("Crédito Visa", {12: "11"}),
        ]
    )
    t = tabela(r)
    assert t.taxas[(12, Bandeira.VISA)] == D("11")
    for b in Bandeira:
        if b is not Bandeira.VISA:
            assert t.taxas[(12, b)] == D("12")


def test_especifica_menor_que_generica_ainda_vence_para_a_bandeira() -> None:
    r = montar_taxas_erp([forma("Crédito", {1: "5"}), forma("Crédito Elo", {1: "2"})])
    assert tabela(r).taxas[(1, Bandeira.ELO)] == D("2")


def test_so_uma_bandeira_as_outras_usam_a_maior_das_que_vieram() -> None:
    r = montar_taxas_erp([forma("Crédito Visa", {1: "3", 2: "5"})])
    t = tabela(r)
    for b in Bandeira:
        assert t.taxas[(1, b)] == D("3")
        assert t.taxas[(2, b)] == D("5")


def test_duas_bandeiras_no_nome_valem_para_as_duas() -> None:
    r = montar_taxas_erp([forma("Crédito Visa/Master", {1: "4"}), forma("Crédito Elo", {1: "6"})])
    t = tabela(r)
    assert t.taxas[(1, Bandeira.VISA)] == D("4")
    assert t.taxas[(1, Bandeira.MASTERCARD)] == D("4")
    assert t.taxas[(1, Bandeira.ELO)] == D("6")
    # sem especifica nem generica: a maior entre as que vieram
    assert t.taxas[(1, Bandeira.AMEX)] == D("6")
    assert t.taxas[(1, Bandeira.HIPERCARD)] == D("6")


def test_alias_de_bandeira_com_duas_palavras() -> None:
    r = montar_taxas_erp([forma("Crédito American Express", {1: "4"}), forma("Credito", {1: "3"})])
    t = tabela(r)
    assert t.taxas[(1, Bandeira.AMEX)] == D("4")
    assert t.taxas[(1, Bandeira.VISA)] == D("3")


def test_nome_so_com_bandeira_conta_como_credito() -> None:
    r = montar_taxas_erp([forma("Visa", {1: "3"})])
    assert tabela(r).taxas[(1, Bandeira.VISA)] == D("3")


def test_cartao_sem_credito_no_nome_conta_como_credito() -> None:
    r = montar_taxas_erp([forma("Cartão", {1: "3"})])
    assert tabela(r).taxas[(1, Bandeira.MASTERCARD)] == D("3")


def test_debito_usa_a_taxa_da_parcela_1_para_todas_as_bandeiras() -> None:
    r = montar_taxas_erp([forma("Débito", {1: "1.99", 2: "9"}), forma("Crédito", {1: "3"})])
    t = tabela(r)
    for b in Bandeira:
        assert t.taxas[(DEBITO, b)] == D("1.99")


def test_debito_nao_vira_parcela_de_credito() -> None:
    r = montar_taxas_erp([forma("Cartão de Débito", {1: "1.99"})])
    t = tabela(r)
    assert {chave for chave, _ in t.taxas} == {DEBITO}


def test_debito_com_bandeira_segue_a_regra_do_credito() -> None:
    r = montar_taxas_erp(
        [forma("Débito", {1: "1"}), forma("Débito Visa", {1: "2"}), forma("Crédito", {1: "3"})]
    )
    t = tabela(r)
    assert t.taxas[(DEBITO, Bandeira.VISA)] == D("2")
    assert t.taxas[(DEBITO, Bandeira.ELO)] == D("1")


def test_duplicadas_valem_a_maior() -> None:
    r = montar_taxas_erp(
        [
            forma("Crédito Visa Stone", {12: "11"}),
            forma("Crédito Visa Cielo", {12: "11.5"}),
            forma("Crédito Visa Rede", {12: "10"}),
        ]
    )
    assert tabela(r).taxas[(12, Bandeira.VISA)] == D("11.5")


def test_genericas_duplicadas_valem_a_maior() -> None:
    r = montar_taxas_erp([forma("Crédito A", {1: "3"}), forma("Crédito B", {1: "4"})])
    assert tabela(r).taxas[(1, Bandeira.AMEX)] == D("4")


def test_nao_cartao_e_inativas_sao_ignorados_sem_aviso() -> None:
    r = montar_taxas_erp(
        [
            forma("PIX", {1: "0"}),
            forma("Dinheiro"),
            forma("APARELHO"),
            forma("Boleto", {1: "2"}),
            forma("Crédito Antigo", {1: "9"}, ativa=False),
            forma("Crédito", {1: "3"}),
            forma("Débito", {1: "1"}),
        ]
    )
    t = tabela(r)
    assert t.taxas[(1, Bandeira.VISA)] == D("3")
    assert r.avisos == ()


def test_so_nao_cartao_resulta_em_none() -> None:
    r = montar_taxas_erp([forma("PIX"), forma("Dinheiro"), forma("APARELHO")])
    assert r.tabela is None
    assert r.avisos == ()


def test_lista_vazia_resulta_em_none() -> None:
    r = montar_taxas_erp([])
    assert r.tabela is None


def test_parcela_fora_de_1_a_21_e_descartada_com_aviso() -> None:
    r = montar_taxas_erp([forma("Crédito", {0: "1", 1: "3", 22: "20"}), forma("Débito", {1: "1"})])
    t = tabela(r)
    chaves = {chave for chave, _ in t.taxas}
    assert chaves == {1, DEBITO}
    assert any("0" in a and "Crédito" in a for a in r.avisos)
    assert any("22" in a and "Crédito" in a for a in r.avisos)


def test_percentual_negativo_e_descartado_com_aviso() -> None:
    r = montar_taxas_erp([forma("Crédito", {1: "3", 2: "-1"}), forma("Débito", {1: "1"})])
    t = tabela(r)
    assert {chave for chave, _ in t.taxas} == {1, DEBITO}
    assert any("2" in a and "negativ" in a for a in r.avisos)


def test_percentual_zero_e_valido() -> None:
    r = montar_taxas_erp([forma("Crédito", {1: "0"}), forma("Débito", {1: "0"})])
    assert tabela(r).taxas[(1, Bandeira.VISA)] == D("0")
    assert r.avisos == ()


def test_so_parcelas_invalidas_resulta_em_none() -> None:
    r = montar_taxas_erp([forma("Crédito", {22: "3"})])
    assert r.tabela is None
    assert r.avisos


def test_forma_de_cartao_sem_taxas_gera_aviso() -> None:
    r = montar_taxas_erp(
        [forma("Crédito Elo"), forma("Crédito", {1: "3"}), forma("Débito", {1: "1"})]
    )
    assert tabela(r).taxas[(1, Bandeira.ELO)] == D("3")
    assert any("Crédito Elo" in a and "sem taxas" in a for a in r.avisos)


def test_so_forma_de_cartao_sem_taxas_resulta_em_none_com_aviso() -> None:
    r = montar_taxas_erp([forma("Crédito")])
    assert r.tabela is None
    assert any("Crédito" in a for a in r.avisos)


def test_aviso_de_debito_ausente() -> None:
    r = montar_taxas_erp([forma("Crédito", {1: "3"})])
    assert tabela(r)
    assert "O ERP não tem taxa de débito" in r.avisos


def test_aviso_de_parcelas_de_credito_faltando() -> None:
    r = montar_taxas_erp(
        [forma("Crédito", {1: "3", 2: "4", 5: "7", 8: "9"}), forma("Débito", {1: "1"})]
    )
    aviso = [a for a in r.avisos if "parcelas" in a.lower()]
    assert len(aviso) == 1
    for faltando in ("3", "4", "6", "7"):
        assert faltando in aviso[0]
    # 1, 2, 5 e 8 vieram
    assert "1," not in aviso[0]


def test_sem_aviso_quando_credito_e_debito_completos() -> None:
    r = montar_taxas_erp(
        [forma("Cartão de crédito", {p: str(p) for p in range(1, 13)}), forma("Débito", {1: "1"})]
    )
    assert r.avisos == ()


def test_so_debito_gera_aviso_de_credito_ausente() -> None:
    r = montar_taxas_erp([forma("Débito", {1: "1"})])
    t = tabela(r)
    assert {chave for chave, _ in t.taxas} == {DEBITO}
    assert "O ERP não tem taxa de crédito" in r.avisos


def test_as_cinco_bandeiras_sempre_preenchidas_em_cada_chave() -> None:
    r = montar_taxas_erp(
        [
            forma("Crédito Visa", {1: "3", 3: "6"}),
            forma("Crédito Elo", {1: "4"}),
            forma("Débito Amex", {1: "2"}),
        ]
    )
    t = tabela(r)
    chaves = {chave for chave, _ in t.taxas}
    assert chaves == {1, 3, DEBITO}
    for chave in chaves:
        for b in Bandeira:
            assert t.taxas[(chave, b)] is not None
    # a Mastercard (referencia do "igual") nunca falta
    assert t.taxas[(1, Bandeira.MASTERCARD)] == D("4")


def test_forma_e_dataclass_imutavel() -> None:
    f = forma("Crédito", {1: "3"})
    assert f.nome == "Crédito"
    assert f.taxas == ((1, D("3")),)
