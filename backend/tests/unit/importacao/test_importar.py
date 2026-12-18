"""Caso de uso ImportarPlanilha com repositorios em memoria."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from app.adapters.outbound.planilhas.leitor import LeitorXlsx
from app.application.config.casos_de_uso import CasosDeUsoConfig
from app.application.config.memoria import MemoriaConexaoErp, criar_casos_em_memoria
from app.application.config.modelos import LojaNaoEncontrada
from app.application.importacao.importar import ImportarPlanilha
from app.domain.conexao_erp import ConexaoErp
from tests.unit.importacao.planilhas import estoque_xlsx, regras_com, taxas_xlsx, troca_xlsx

TROCA_OK = [
    ["iPhone 16", 128, 3100, 600, 300, 0, 190, 80],
    ["iPhone 15", 256, 2800, 500, 250, 0, 150, 80],
]
ESTOQUE_OK = [
    ["A1", "iPhone 15 Pro", 256, "Titânio", "novo", 7500, 2, None],
    ["A2", "iPhone 13", 128, "Preto", "seminovo", 3200, 1, 91],
]

AGORA_TAXAS = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)

Ctx = tuple[CasosDeUsoConfig, ImportarPlanilha, UUID]


@pytest.fixture
async def ctx() -> Ctx:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("Loja")
    return casos, ImportarPlanilha(casos, LeitorXlsx()), loja


async def test_validar_nao_grava(ctx: Ctx) -> None:
    casos, imp, loja = ctx
    r = await imp.executar(loja, "troca", troca_xlsx(TROCA_OK), "validar")
    assert r.ok and r.erros == [] and r.resumo["linhas"] == 2
    assert (await casos.obter_troca(loja)).linhas_apple == ()


async def test_aplicar_troca(ctx: Ctx) -> None:
    casos, imp, loja = ctx
    r = await imp.executar(loja, "troca", troca_xlsx(TROCA_OK), "aplicar")
    assert r.ok
    assert len((await casos.obter_troca(loja)).linhas_apple) == 2


async def test_aplicar_com_erro_nao_grava_nada(ctx: Ctx) -> None:
    casos, imp, loja = ctx
    await imp.executar(loja, "troca", troca_xlsx(TROCA_OK), "aplicar")
    ruim = troca_xlsx(
        [["iPhone 16", 128, 3100, 600, 300, 0, 190, 80], ["iPhone 15", "x", 1, 0, 0, 0, 0, 80]]
    )
    r = await imp.executar(loja, "troca", ruim, "aplicar")
    assert not r.ok and r.erros[0].caminho == "troca!B3"
    assert len((await casos.obter_troca(loja)).linhas_apple) == 2  # tabela anterior intacta


async def test_erro_de_negocio_mapeado_para_celula(ctx: Ctx) -> None:
    _, imp, loja = ctx
    # desconto de tela (D3) maior que o valor base
    planilha = troca_xlsx(
        [["iPhone 16", 128, 3100, 0, 0, 0, 0, 80], ["iPhone 15", 128, 500, 900, 0, 0, 0, 80]]
    )
    r = await imp.executar(loja, "troca", planilha, "aplicar")
    assert not r.ok
    assert [e.caminho for e in r.erros] == ["troca!D3"]


async def test_linha_repetida_aponta_celula_do_modelo(ctx: Ctx) -> None:
    _, imp, loja = ctx
    linha = ["iPhone 16", 128, 3100, 0, 0, 0, 0, 80]
    r = await imp.executar(loja, "troca", troca_xlsx([linha, linha]), "validar")
    assert [e.caminho for e in r.erros] == ["troca!A3"]


async def test_planilha_vazia_e_erro(ctx: Ctx) -> None:
    _, imp, loja = ctx
    r = await imp.executar(loja, "troca", troca_xlsx([[None] * 8]), "aplicar")
    assert not r.ok and r.erros[0].caminho == "troca"


async def test_estoque_aplicar(ctx: Ctx) -> None:
    casos, imp, loja = ctx
    r = await imp.executar(loja, "estoque", estoque_xlsx(ESTOQUE_OK), "aplicar")
    assert r.ok and r.resumo["linhas"] == 2
    assert [x.sku for x in await casos.obter_estoque(loja)] == ["A1", "A2"]


async def test_taxas_aplicar_grava_preco_e_taxas(ctx: Ctx) -> None:
    casos, imp, loja = ctx
    planilha = taxas_xlsx([[1, 1.99, "igual", None, None, None]])
    r = await imp.executar(loja, "taxas", planilha, "aplicar")
    assert r.ok
    preco = await casos.obter_preco(loja)
    assert preco is not None and preco.regras.max_parcelas == 18
    assert len((await casos.obter_taxas(loja)).taxas) == 2


async def test_taxas_com_regra_invalida_nao_grava_taxas(ctx: Ctx) -> None:
    casos, imp, loja = ctx
    planilha = taxas_xlsx(
        [[1, 1.99, None, None, None, None]],
        regras_com(**{"Máximo_de_parcelas": 99}),
    )
    r = await imp.executar(loja, "taxas", planilha, "aplicar")
    assert not r.ok
    assert "regras!B2" in [e.caminho for e in r.erros]
    assert (await casos.obter_taxas(loja)).taxas == {}


async def test_loja_inexistente(ctx: Ctx) -> None:
    _, imp, _ = ctx
    with pytest.raises(LojaNaoEncontrada):
        await imp.executar(uuid4(), "troca", troca_xlsx(TROCA_OK), "validar")


async def test_commit_e_rollback_chamados() -> None:
    casos = criar_casos_em_memoria()
    loja = await casos.criar_loja("L")
    eventos: list[str] = []

    async def commit() -> None:
        eventos.append("commit")

    async def rollback() -> None:
        eventos.append("rollback")

    imp = ImportarPlanilha(casos, LeitorXlsx(), commit=commit, rollback=rollback)
    await imp.executar(loja, "troca", troca_xlsx(TROCA_OK), "validar")
    assert eventos == []
    await imp.executar(loja, "troca", troca_xlsx(TROCA_OK), "aplicar")
    assert eventos == ["commit"]

    async def quebra(*_: object) -> None:
        raise RuntimeError("falha no banco")

    casos.atualizar_troca = quebra  # type: ignore[method-assign]
    with pytest.raises(RuntimeError):
        await imp.executar(loja, "troca", troca_xlsx(TROCA_OK), "aplicar")
    assert eventos == ["commit", "rollback"]


async def test_estoque_importado_grava_cor_normalizada_e_soma_iguais(ctx: Ctx) -> None:
    casos, imp, loja = ctx
    planilha = estoque_xlsx(
        [
            ["A1", "iPhone 16 Pro", 256, "Deserte Titanium", "novo", 7500, 2, None],
            ["A2", "iPhone 16 Pro", 256, "Titânio Deserto", "novo", 7500, 1, None],
            ["A3", "iPhone 13", 128, "Preto", "seminovo", 3200, 1, 91],
            ["A4", "iPhone 13", 128, "Preto", "seminovo", 3000, 1, 85],
            ["A5", "iPhone 13", 256, "Xablau", "novo", 3500, 1, None],
        ]
    )
    r = await imp.executar(loja, "estoque", planilha, "aplicar")
    assert r.ok
    assert r.resumo["cores_desconhecidas"] == {"Xablau": 1}
    assert r.resumo["mesclados"] == 1
    gravadas = {x.sku: x for x in await casos.obter_estoque(loja)}
    assert sorted(gravadas) == ["A1", "A3", "A4", "A5"]
    assert gravadas["A1"].cor == "Desert Titanium" and gravadas["A1"].quantidade == 3
    assert gravadas["A3"].cor == "Black"  # bateria diferente: continuam separados


async def test_validar_estoque_nao_grava_mas_ja_mostra_o_relatorio_do_catalogo(ctx: Ctx) -> None:
    casos, imp, loja = ctx
    planilha = estoque_xlsx([["A1", "iPhone 15", 128, "Xablau", "novo", 4000, 1, None]])
    r = await imp.executar(loja, "estoque", planilha, "validar")
    assert r.ok and r.resumo["cores_desconhecidas"] == {"Xablau": 1}
    assert await casos.obter_estoque(loja) == []


async def test_taxas_do_erp_grava_so_regras() -> None:
    """Spec 038: com as taxas vindas do ERP a planilha so atualiza as regras de preco."""
    conexoes = MemoriaConexaoErp()
    casos = criar_casos_em_memoria(conexoes_erp=conexoes)
    loja = await casos.criar_loja("Loja")
    await conexoes.salvar(ConexaoErp(loja_id=loja, system_unit_id=4))
    await conexoes.registrar_taxas(loja, do_erp=True, em=AGORA_TAXAS, avisos=[])
    imp = ImportarPlanilha(casos, LeitorXlsx())
    planilha = taxas_xlsx([[1, 1.99, "igual", None, None, None]])

    validado = await imp.executar(loja, "taxas", planilha, "validar")
    r = await imp.executar(loja, "taxas", planilha, "aplicar")

    assert validado.ok and validado.resumo["avisos"] == ["Taxas ignoradas: vêm do ERP"]
    assert r.ok
    assert r.resumo["avisos"] == ["Taxas ignoradas: vêm do ERP"]
    assert r.resumo["taxas"] == 0 and r.resumo["regras"] is True
    preco = await casos.obter_preco(loja)
    assert preco is not None and preco.regras.max_parcelas == 18  # as regras entraram
    assert (await casos.obter_taxas(loja)).taxas == {}  # a tabela nao foi tocada


async def test_taxas_do_erp_aceita_planilha_so_com_regras() -> None:
    conexoes = MemoriaConexaoErp()
    casos = criar_casos_em_memoria(conexoes_erp=conexoes)
    loja = await casos.criar_loja("Loja")
    await conexoes.salvar(ConexaoErp(loja_id=loja, system_unit_id=4))
    await conexoes.registrar_taxas(loja, do_erp=True, em=AGORA_TAXAS, avisos=[])

    r = await ImportarPlanilha(casos, LeitorXlsx()).executar(
        loja, "taxas", taxas_xlsx([]), "aplicar"
    )

    assert r.ok
    assert (await casos.obter_taxas(loja)).taxas == {}


async def test_taxas_com_opcao_desligada_ou_da_planilha_gravam_normalmente() -> None:
    conexoes = MemoriaConexaoErp()
    casos = criar_casos_em_memoria(conexoes_erp=conexoes)
    loja = await casos.criar_loja("Loja")
    await conexoes.salvar(ConexaoErp(loja_id=loja, system_unit_id=4, usar_taxas_erp=False))
    r = await ImportarPlanilha(casos, LeitorXlsx()).executar(
        loja, "taxas", taxas_xlsx([[1, 1.99, "igual", None, None, None]]), "aplicar"
    )
    assert r.ok and "avisos" not in r.resumo
    assert len((await casos.obter_taxas(loja)).taxas) == 2


async def test_estoque_com_erp_recusa_a_planilha_e_nao_grava() -> None:
    """Spec 058: com conexao ERP salva o estoque vem do ERP; a planilha traz o erro e nada grava."""
    conexoes = MemoriaConexaoErp()
    casos = criar_casos_em_memoria(conexoes_erp=conexoes)
    loja = await casos.criar_loja("Loja")
    await conexoes.salvar(ConexaoErp(loja_id=loja, system_unit_id=4))
    imp = ImportarPlanilha(casos, LeitorXlsx())
    planilha = estoque_xlsx(ESTOQUE_OK)
    texto = "O estoque desta loja vem do ERP. Para mudar um aparelho, use a tela Estoque."

    for modo in ("validar", "aplicar"):
        r = await imp.executar(loja, "estoque", planilha, modo)  # type: ignore[arg-type]
        assert not r.ok
        assert [(e.caminho, e.mensagem) for e in r.erros] == [("estoque", texto)]
    assert await casos.obter_estoque(loja) == []


async def test_estoque_sem_erp_continua_gravando() -> None:
    conexoes = MemoriaConexaoErp()
    casos = criar_casos_em_memoria(conexoes_erp=conexoes)  # repositorio ligado, sem conexao salva
    loja = await casos.criar_loja("Loja")
    r = await ImportarPlanilha(casos, LeitorXlsx()).executar(
        loja, "estoque", estoque_xlsx(ESTOQUE_OK), "aplicar"
    )
    assert r.ok
    assert len(await casos.obter_estoque(loja)) == 2
