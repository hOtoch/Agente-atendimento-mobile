"""Opcao da loja "mostrar ao cliente quanto vale o aparelho da troca" (spec 028, issue #442)."""

from __future__ import annotations

from app.adapters.outbound.planilhas.leitor import LeitorXlsx
from app.application.config.memoria import criar_casos_em_memoria
from app.application.importacao.importar import ImportarPlanilha
from app.domain.troca import TabelaTroca
from tests.unit.config.test_casos_de_uso import linha_troca
from tests.unit.importacao.planilhas import troca_xlsx

TROCA_PLANILHA = [["iPhone 16", 128, 3100, 600, 300, 0, 190, 80]]


def test_padrao_do_dominio_e_desmarcado() -> None:
    assert TabelaTroca().mostrar_valor_troca is False


async def test_loja_sem_tabela_le_desmarcado() -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    assert (await casos.obter_troca(loja)).mostrar_valor_troca is False


async def test_ida_e_volta_da_opcao() -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    gravada = await casos.atualizar_troca(loja, [linha_troca()], mostrar_valor_troca=True)
    assert gravada.mostrar_valor_troca is True
    assert (await casos.obter_troca(loja)).mostrar_valor_troca is True
    await casos.atualizar_troca(loja, [linha_troca()], mostrar_valor_troca=False)
    assert (await casos.obter_troca(loja)).mostrar_valor_troca is False


async def test_atualizar_sem_informar_a_opcao_mantem_a_gravada() -> None:
    """A importacao da planilha so troca as linhas: nao pode desmarcar a opcao da loja."""
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    await casos.atualizar_troca(loja, [linha_troca()], mostrar_valor_troca=True)
    tabela = await casos.atualizar_troca(loja, [linha_troca(modelo="iphone 15")])
    assert tabela.mostrar_valor_troca is True
    assert len(tabela.linhas_apple) == 1


async def test_importar_planilha_de_troca_nao_desmarca_a_opcao() -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    await casos.atualizar_troca(loja, [linha_troca()], mostrar_valor_troca=True)

    imp = ImportarPlanilha(casos, LeitorXlsx())
    relatorio = await imp.executar(loja, "troca", troca_xlsx(TROCA_PLANILHA), "aplicar")

    assert relatorio.ok
    assert (await casos.obter_troca(loja)).mostrar_valor_troca is True
