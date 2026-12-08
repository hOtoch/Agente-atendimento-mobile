"""Exemplo de preco ("Como o cliente vai ver"): mesma conta que a IA, sem desconto nem troca."""

from decimal import Decimal

from app.domain.pagamento import (
    DEBITO,
    DescontoPixNenhum,
    DescontoPixPercentual,
    ParcelaAte,
    RegraDebito,
    RegrasPreco,
    TabelaTaxas,
    exemplo_preco,
)
from app.domain.valores import Bandeira, Dinheiro

PRECO = Dinheiro.de("3000")
SEM_TAXAS = TabelaTaxas({})


def _taxas(**por_chave: str) -> TabelaTaxas:
    """`p12="10.54"` = 12x da Mastercard; `debito="1.5"` = debito."""
    taxas: dict[tuple[int | str, Bandeira], Decimal | None] = {}
    for nome, valor in por_chave.items():
        chave = DEBITO if nome == "debito" else int(nome[1:])
        taxas[(chave, Bandeira.MASTERCARD)] = Decimal(valor)
    return TabelaTaxas(taxas)


def _regras(**kw: object) -> RegrasPreco:
    base: dict[str, object] = {
        "max_parcelas": 12,
        "repassa_taxa": False,
        "desconto_pix": DescontoPixNenhum(),
        "aceita_entrada_mais_cartao": False,
    }
    return RegrasPreco(**{**base, **kw})  # type: ignore[arg-type]


def test_pix_com_desconto_percentual() -> None:
    regras = _regras(desconto_pix=DescontoPixPercentual(Decimal(5)))
    ex = exemplo_preco(PRECO, regras, SEM_TAXAS, aceita_debito=True)
    assert ex.preco == PRECO
    assert ex.pix == Dinheiro.de("2850.00")


def test_parcela_maxima_sem_repasse_de_taxa() -> None:
    ex = exemplo_preco(PRECO, _regras(), SEM_TAXAS, aceita_debito=True)
    assert ex.parcela_maxima == ParcelaAte(12, Dinheiro.de("250.00"), False)
    assert ex.sem_juros is None
    assert ex.depende_de_taxas is False


def test_repasse_sem_taxas_cadastradas_nao_levanta() -> None:
    ex = exemplo_preco(PRECO, _regras(repassa_taxa=True), SEM_TAXAS, aceita_debito=True)
    assert ex.parcela_maxima is None
    assert ex.depende_de_taxas is True
    assert ex.debito is None  # debito com_taxa tambem depende de taxa


def test_repasse_com_taxas_usa_a_taxa_do_maximo() -> None:
    taxas = _taxas(p12="10.54", debito="1.50")
    ex = exemplo_preco(PRECO, _regras(repassa_taxa=True), taxas, aceita_debito=True)
    assert ex.parcela_maxima == ParcelaAte(12, Dinheiro.de("276.35"), False)
    assert ex.debito == Dinheiro.de("3045.00")
    assert ex.depende_de_taxas is False


def test_sem_juros_ate_6_com_repasse() -> None:
    regras = _regras(repassa_taxa=True, sem_juros_ate=6)
    ex = exemplo_preco(PRECO, regras, SEM_TAXAS, aceita_debito=True)
    assert ex.sem_juros == ParcelaAte(6, Dinheiro.de("500.00"), False)
    assert ex.parcela_maxima is None
    assert ex.depende_de_taxas is True


def test_sem_juros_so_com_repasse_e_pelo_menos_2() -> None:
    sem_repasse = exemplo_preco(PRECO, _regras(sem_juros_ate=6), SEM_TAXAS, aceita_debito=True)
    assert sem_repasse.sem_juros is None
    um = exemplo_preco(PRECO, _regras(repassa_taxa=True), SEM_TAXAS, aceita_debito=True)
    assert um.sem_juros is None


def test_sem_juros_ate_o_maximo_nao_depende_de_taxas() -> None:
    regras = _regras(repassa_taxa=True, sem_juros_ate=12)
    ex = exemplo_preco(PRECO, regras, SEM_TAXAS, aceita_debito=False)
    assert ex.parcela_maxima == ParcelaAte(12, Dinheiro.de("250.00"), False)
    assert ex.depende_de_taxas is False


def test_loja_que_nao_aceita_debito() -> None:
    ex = exemplo_preco(PRECO, _regras(), SEM_TAXAS, aceita_debito=False)
    assert ex.debito is None
    assert ex.depende_de_taxas is False


def test_debito_normal_e_com_desconto() -> None:
    normal = _regras(regra_debito=RegraDebito.NORMAL, repassa_taxa=True, max_parcelas=1)
    assert exemplo_preco(PRECO, normal, SEM_TAXAS, aceita_debito=True).debito == PRECO
    desc = _regras(regra_debito=RegraDebito.DESCONTO, desconto_debito_pct=Decimal(2))
    ex = exemplo_preco(PRECO, desc, SEM_TAXAS, aceita_debito=True)
    assert ex.debito == Dinheiro.de("2940.00")


def test_loja_que_nao_parcela() -> None:
    ex = exemplo_preco(PRECO, _regras(max_parcelas=1), SEM_TAXAS, aceita_debito=True)
    assert ex.parcela_maxima is None
    assert ex.depende_de_taxas is False
