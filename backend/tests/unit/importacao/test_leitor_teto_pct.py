"""Planilha de taxas e regras: coluna opcional "Desconto maximo (%)" (spec 024, issue #406)."""

from decimal import Decimal

from app.adapters.outbound.planilhas.leitor import ler_taxas
from tests.unit.importacao.planilhas import REGRAS_OK, taxas_xlsx

D = Decimal


def test_sem_a_pergunta_teto_pct_fica_nulo() -> None:
    _, regras = ler_taxas(taxas_xlsx([]))
    assert regras.erros == []
    assert regras.entrada is not None
    assert regras.entrada.desconto_teto_pct is None
    assert regras.entrada.desconto_teto == D("100")  # a pergunta em reais segue valendo


def test_pergunta_em_percentual_vira_teto_pct() -> None:
    linhas = [*REGRAS_OK, ["Desconto máximo (%)", "7,5"]]
    _, regras = ler_taxas(taxas_xlsx([], linhas))
    assert regras.erros == []
    assert regras.entrada is not None
    assert regras.entrada.desconto_teto_pct == D("7.5")
    assert regras.entrada.desconto_teto == D("100")
    assert regras.origens["desconto_teto_pct"] == f"regras!B{len(linhas) + 1}"


def test_pergunta_em_branco_fica_nula() -> None:
    linhas = [*REGRAS_OK, ["Desconto máximo (%)", None]]
    _, regras = ler_taxas(taxas_xlsx([], linhas))
    assert regras.erros == []
    assert regras.entrada is not None
    assert regras.entrada.desconto_teto_pct is None


def test_valor_invalido_aponta_a_celula() -> None:
    linhas = [*REGRAS_OK, ["Desconto máximo (%)", "muito"]]
    _, regras = ler_taxas(taxas_xlsx([], linhas))
    assert [e.caminho for e in regras.erros] == [f"regras!B{len(linhas) + 1}"]
