"""`SincronizarEstoqueErp` com o cadastro por loja (spec 042, EQ-303): fila, vistos e queda forte.

Reusa a fonte falsa de `test_sincronizar_estoque_erp` (porta `FonteEstoqueErp`); nenhuma rede.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

from app.application.estoque_erp import STATUS_ERRO
from app.domain.cadastro_erp import (
    CorrecaoItem,
    ItemCadastro,
    MotivoPendencia,
    Pendente,
    RegrasCadastroErp,
    TextoVisto,
    VistosErp,
)
from app.domain.valores import Dinheiro
from tests.unit.application.test_sincronizar_estoque_erp import (
    AGORA,
    UnidadeFalsa,
    linha,
    montar,
)


def pendente(erp_id: int, *motivos: MotivoPendencia) -> Pendente:
    item = ItemCadastro(
        erp_produto_id=erp_id,
        sku=f"MP-{erp_id}",
        tipo="ANDROID",
        acessorio=False,
        peca=False,
        servico=False,
        disponibilidade="DISPONIVEL.",
        quantidade=1,
        preco=Dinheiro.de(Decimal("1500")),
        modelo_texto="MOTO G6",
        descricao=None,
        marca="MOTOROLA",
        estado_texto=None,
        estado_id=None,
        capacidade_texto=None,
        capacidade_id=None,
        cor_texto=None,
        bateria_pct=None,
        tem_imei=True,
    )
    return Pendente(item, motivos, CorrecaoItem(), f"assinatura-{erp_id}")


VISTOS = VistosErp(
    tipos=(TextoVisto("ANDROID", 3, 3, ("MOTO G6",)),),
    disponibilidades=(TextoVisto("DISPONIVEL.", 3, 3, ()),),
)
SO_PENDENTES = (
    pendente(1, MotivoPendencia.TIPO_NAO_CLASSIFICADO, MotivoPendencia.MODELO_INCERTO),
    pendente(2, MotivoPendencia.MODELO_INCERTO),
    pendente(3, MotivoPendencia.ESTADO_INCERTO),
)


async def test_leitura_com_zero_importados_mantem_o_estoque_e_grava_fila_e_vistos() -> None:
    c = montar({4: UnidadeFalsa({None: []}, lidos=3, pendentes=SO_PENDENTES, vistos=VISTOS)})
    conexao = await c.ligar()
    await c.estoque.substituir(conexao.loja_id, [linha("VELHO", erp_id=9)])

    resultado = await c.caso.sincronizar(conexao)

    assert resultado.status == STATUS_ERRO
    assert [x.sku for x in await c.estoque.listar(conexao.loja_id)] == ["VELHO"]
    fila = await c.cadastro.listar_pendentes(conexao.loja_id)
    assert sorted(g.pendente.item.erp_produto_id for g in fila) == [1, 2, 3]
    assert await c.cadastro.obter_vistos(conexao.loja_id) == VISTOS
    gravada = await c.estado(conexao)
    assert gravada.ultimo_status == STATUS_ERRO
    assert "3 aguardam" in gravada.ultimo_relatorio["erro"]  # type: ignore[index]
    assert gravada.ultimo_relatorio["pendentes"] == 3  # type: ignore[index]
    assert c.transacoes == ["rollback", "commit"]


async def test_leitura_ok_grava_a_fila_e_os_vistos_junto_com_o_estoque() -> None:
    unidade = UnidadeFalsa(
        {None: [linha("A-1", erp_id=11)]}, lidos=3, pendentes=SO_PENDENTES, vistos=VISTOS
    )
    c = montar({4: unidade})
    conexao = await c.ligar()

    resultado = await c.caso.sincronizar(conexao)

    assert resultado.status == "ok"
    assert [x.sku for x in await c.estoque.listar(conexao.loja_id)] == ["A-1"]
    assert len(await c.cadastro.listar_pendentes(conexao.loja_id)) == 3
    assert await c.cadastro.obter_vistos(conexao.loja_id) == VISTOS
    assert resultado.relatorio["pendentes"] == 3
    assert resultado.relatorio["pendentes_por_motivo"] == {
        "tipo_nao_classificado": 1,
        "modelo_incerto": 2,
        "estado_incerto": 1,
    }
    assert c.transacoes == ["commit"]


async def test_fila_so_guarda_o_que_veio_na_ultima_leitura() -> None:
    unidade = UnidadeFalsa({None: [linha("A-1", erp_id=11)]}, lidos=3, pendentes=SO_PENDENTES)
    c = montar({4: unidade})
    conexao = await c.ligar()
    await c.caso.sincronizar(conexao)

    unidade.pendentes = SO_PENDENTES[:1]
    await c.caso.sincronizar(conexao)

    fila = await c.cadastro.listar_pendentes(conexao.loja_id)
    assert [g.pendente.item.erp_produto_id for g in fila] == [1]


async def test_sem_vistos_na_leitura_a_fila_ainda_e_gravada() -> None:
    unidade = UnidadeFalsa({None: [linha("A-1", erp_id=11)]}, lidos=2, pendentes=SO_PENDENTES[:1])
    c = montar({4: unidade})
    conexao = await c.ligar()
    await c.caso.sincronizar(conexao)
    assert len(await c.cadastro.listar_pendentes(conexao.loja_id)) == 1


async def test_as_regras_da_loja_vao_para_a_traducao() -> None:
    unidade = UnidadeFalsa({None: [linha("A-1", erp_id=11)]})
    c = montar({4: unidade})
    conexao = await c.ligar()
    regras = replace(RegrasCadastroErp.padrao(), tipos_celular=frozenset({"android", "ios"}))
    await c.cadastro.salvar_regras(conexao.loja_id, regras, em=AGORA)

    await c.caso.sincronizar(conexao)

    assert unidade.regras_recebidas == [regras]


async def test_loja_sem_regras_salvas_usa_as_padrao() -> None:
    unidade = UnidadeFalsa({None: [linha("A-1", erp_id=11)]})
    c = montar({4: unidade})
    await c.caso.sincronizar(await c.ligar())
    assert unidade.regras_recebidas == [RegrasCadastroErp.padrao()]


async def test_queda_forte_no_relatorio() -> None:
    linhas = [linha(f"A-{i}", erp_id=i, gb=64 + i) for i in range(1, 5)]
    unidade = UnidadeFalsa({None: linhas[:2]}, lidos=2)
    c = montar({4: unidade})
    conexao = await c.ligar(ultimo_bom_importados=10)

    resultado = await c.caso.sincronizar(conexao)

    assert resultado.status == "ok"
    assert resultado.relatorio["importados"] == 2
    assert resultado.relatorio["queda_forte"] is True


async def test_sem_queda_forte_com_metade_ou_mais_do_ultimo_bom() -> None:
    unidade = UnidadeFalsa({None: [linha(f"A-{i}", erp_id=i, gb=64 + i) for i in range(1, 6)]})
    c = montar({4: unidade})
    conexao = await c.ligar(ultimo_bom_importados=10)
    assert (await c.caso.sincronizar(conexao)).relatorio["queda_forte"] is False


async def test_sem_ultimo_bom_nao_ha_queda_forte() -> None:
    c = montar({4: UnidadeFalsa({None: [linha("A-1", erp_id=11)]})})
    resultado = await c.caso.sincronizar(await c.ligar())
    assert resultado.relatorio["queda_forte"] is False


async def test_zero_importados_depois_de_um_bom_e_queda_forte_e_nao_apaga_o_ultimo_bom() -> None:
    c = montar({4: UnidadeFalsa({None: []}, lidos=3, pendentes=SO_PENDENTES, vistos=VISTOS)})
    conexao = await c.ligar(ultimo_bom_importados=40)

    resultado = await c.caso.sincronizar(conexao)

    assert resultado.relatorio["queda_forte"] is True
    assert (await c.estado(conexao)).ultimo_bom_importados == 40  # so leitura "ok" move a base


async def test_leitura_ok_vira_o_novo_ultimo_bom() -> None:
    c = montar(
        {4: UnidadeFalsa({None: [linha("A-1", erp_id=11), linha("A-2", erp_id=12, gb=512)]})}
    )
    conexao = await c.ligar(ultimo_bom_importados=40)

    await c.caso.sincronizar(conexao)

    gravada = await c.estado(conexao)
    assert gravada.ultimo_bom_importados == 2
    assert gravada.ultimo_bom_em == AGORA


async def test_cron_aplica_as_regras_de_cada_loja_que_divide_a_unidade() -> None:
    unidade = UnidadeFalsa({"Loja A": [linha("A-1", erp_id=1)], "Loja B": [linha("B-1", erp_id=2)]})
    c = montar({4: unidade})
    a = await c.ligar(filtro_loja="Loja A")
    b = await c.ligar(filtro_loja="Loja B")
    regras_b = replace(RegrasCadastroErp.padrao(), tipos_celular=frozenset({"android"}))
    await c.cadastro.salvar_regras(b.loja_id, regras_b, em=AGORA)

    await c.caso.sincronizar_vencidas()

    assert c.fonte.lidas == [4]  # uma leitura so para as duas lojas
    assert sorted(map(repr, unidade.regras_recebidas)) == sorted(
        map(repr, [RegrasCadastroErp.padrao(), regras_b])
    )
    assert a.loja_id != b.loja_id


async def test_conexao_em_memoria_so_move_o_ultimo_bom_com_status_ok_e_importados_inteiro() -> None:
    c = montar()
    conexao = await c.ligar(ultimo_bom_importados=7)
    loja = conexao.loja_id

    await c.conexoes.registrar_sincronizacao(
        loja, em=AGORA, status=STATUS_ERRO, relatorio={"importados": 0}
    )
    await c.conexoes.registrar_sincronizacao(loja, em=AGORA, status="ok", relatorio={"x": 1})
    await c.conexoes.registrar_sincronizacao(loja, em=AGORA, status="ok", relatorio=None)
    assert (await c.estado(conexao)).ultimo_bom_importados == 7

    await c.conexoes.registrar_sincronizacao(
        loja, em=AGORA, status="ok", relatorio={"importados": 12}
    )
    gravada = await c.estado(conexao)
    assert (gravada.ultimo_bom_importados, gravada.ultimo_bom_em) == (12, AGORA)
