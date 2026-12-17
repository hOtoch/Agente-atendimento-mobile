"""`InventarioMercadoPhone.para_loja(filtro, regras)`: tradução pelas regras da loja (spec 042).

Itens no formato cru do `list_inventory`. A Laviola é o caso real de 2026-12-15 (fixture
anonimizada): tipo ANDROID/IOS e disponibilidade "DISPONIVEL." faziam o mapeamento antigo
descartar o estoque inteiro. Os demais itens são sintéticos.
"""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.adapters.outbound.mercadophone.fonte import InventarioMercadoPhone
from app.adapters.outbound.mercadophone.mapear import item_cadastro, mapa_de_marcas
from app.application.config.modelos import LinhaEstoqueLocal
from app.domain.cadastro_erp import ImportadoVisto, MotivoPendencia, RegrasCadastroErp
from app.domain.cadastro_erp_traducao import assinatura, chave_modelo
from app.domain.estoque import Condicao
from app.domain.oferta import MotivoDescarte
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho
from tests.mercadophone_falso import MARCAS_PADRAO, item

FIXTURE = Path(__file__).parents[2].parent / "fixtures" / "mercadophone" / "laviola_2026_12_15.json"
PADRAO = RegrasCadastroErp.padrao()


def _laviola() -> InventarioMercadoPhone:
    dados = json.loads(FIXTURE.read_text(encoding="utf-8"))
    marcas = {int(k): v for k, v in dados["marcas"].items()}
    return InventarioMercadoPhone(tuple(dados["itens"]), marcas)


def _inventario(*itens: dict[str, Any]) -> InventarioMercadoPhone:
    return InventarioMercadoPhone(tuple(itens), mapa_de_marcas(MARCAS_PADRAO))


def _regras_laviola() -> RegrasCadastroErp:
    return replace(
        PADRAO,
        tipos_celular=frozenset({"android", "ios"}),
        disponiveis=frozenset({"disponivel.", "disponivel para venda"}),
    )


# --- equivalência com o mapeamento antigo (regras padrão) ---


def test_modelo_com_capacidade_ou_estado_no_nome_continua_entrando_com_o_padrao() -> None:
    """Revisão do PR #481 (2026-12-15): com as regras padrão, um item que o mapeamento antigo
    importava (marca do ERP, estado e capacidade em campo próprio) não pode virar pendente só
    porque o `aparelhoDescricao` traz capacidade ou estado no nome."""
    nomes = [
        (1, "GALAXY A15 128GB", 502, "Samsung"),
        (2, "IPHONE 13 128GB", 501, "Apple"),
        (3, "IPHONE 13 SEMINOVO", 501, "Apple"),
        (4, "GALAXY A54 NOVO", 502, "Samsung"),
    ]
    itens = [item(i, modelo=nome, marca_id=marca_id) for i, nome, marca_id, _ in nomes]

    leitura = _inventario(*itens).para_loja(None, PADRAO)

    assert leitura.pendentes == ()
    assert [linha.modelo for linha in leitura.linhas] == [
        ModeloAparelho.de(nome, marca) for _, nome, _, marca in nomes
    ]


def test_iphone_sem_marca_no_erp_com_capacidade_ou_estado_no_nome_continua_entrando() -> None:
    """Revisão do PR #481, rodada 2 (2026-12-15): sem `marcaId`, o mapeamento antigo deduzia
    Apple pelo prefixo IPHONE; com as regras padrão esses itens não podem virar pendentes."""
    nomes = ["IPHONE 13 128GB", "IPHONE 13 SEMINOVO", "Iphone 11 64gb seminovo"]
    itens = [item(i, modelo=nome, marca_id=None) for i, nome in enumerate(nomes, start=1)]  # type: ignore[arg-type]

    leitura = _inventario(*itens).para_loja(None, PADRAO)

    assert leitura.pendentes == ()
    assert [linha.modelo for linha in leitura.linhas] == [
        ModeloAparelho.de(nome, "Apple") for nome in nomes
    ]


def test_regras_padrao_importam_as_mesmas_linhas_de_antes() -> None:
    """Itens sintéticos de sempre + regras padrão: as linhas são as que o mapeamento antigo dava."""
    itens = [
        item(1),
        item(
            2, modelo="GALAXY S24", marca_id=502, estado="LACRADO", capacidade="128gb", preco=3100
        ),
        item(3, quantidade=0),
        item(4, preco=0.01),
        item(5, tipo="Acessório", modelo="CAPINHA", marca_id=999),
    ]
    leitura = _inventario(*itens).para_loja(None, PADRAO)

    assert leitura.linhas == (
        LinhaEstoqueLocal(
            sku="TESTE-00001",
            modelo=ModeloAparelho.de("iPhone 15 Pro", "Apple"),
            capacidade=Capacidade("256gb"),
            cor="Preto",
            condicao=Condicao.SEMINOVO,
            preco_pix=Dinheiro.de(Decimal("4200")),
            quantidade=1,
            bateria_pct=None,
            erp_produto_id=1,
        ),
        LinhaEstoqueLocal(
            sku="TESTE-00002",
            modelo=ModeloAparelho.de("Galaxy S24", "Samsung"),
            capacidade=Capacidade("128gb"),
            cor="Preto",
            condicao=Condicao.NOVO,
            preco_pix=Dinheiro.de(Decimal("3100")),
            quantidade=1,
            bateria_pct=None,
            erp_produto_id=2,
        ),
    )
    assert leitura.lidos == 5
    assert leitura.pendentes == ()
    assert leitura.descartes == {
        MotivoDescarte.SEM_QUANTIDADE: 1,
        MotivoDescarte.SEM_PRECO: 1,
        MotivoDescarte.NAO_E_CELULAR: 1,
    }


def test_filtro_de_loja_conta_outra_loja_antes_de_traduzir() -> None:
    itens = [item(1, obs="Loja A | vitrine"), item(2, obs="Loja B", preco=0), item(3, obs="Loja A")]
    leitura = _inventario(*itens).para_loja("Loja A", PADRAO)
    assert [x.erp_produto_id for x in leitura.linhas] == [1, 3]
    assert (leitura.lidos, leitura.outra_loja) == (3, 1)
    assert leitura.descartes == {}


def test_item_malformado_conta_como_descarte_e_de_outra_loja_como_outra_loja() -> None:
    sem_id = {**item(9), "id": None}
    de_outra_loja_sem_id = {**item(10, obs="Loja B"), "id": None}
    inventario = InventarioMercadoPhone(
        (item(1), sem_id, "lixo", de_outra_loja_sem_id),  # type: ignore[arg-type]
        mapa_de_marcas(MARCAS_PADRAO),
    )
    leitura = inventario.para_loja("Loja A", PADRAO)
    assert len(leitura.linhas) == 1
    assert leitura.descartes == {MotivoDescarte.ITEM_MALFORMADO: 2}
    assert leitura.outra_loja == 1
    assert leitura.lidos == 4


# --- Laviola ---


def test_laviola_iphones_entram_androids_pendentes() -> None:
    leitura = _laviola().para_loja(None, _regras_laviola())

    assert leitura.lidos == 105
    assert leitura.linhas, "com ANDROID/IOS e 'disponivel.' classificados, os iPhones entram"
    iphone = next(x for x in leitura.linhas if x.erp_produto_id == 900000)
    assert iphone.sku == "MP-900000"
    assert iphone.modelo == ModeloAparelho.de("iPhone 13")
    assert iphone.condicao is Condicao.NOVO
    moto = next(p for p in leitura.pendentes if p.item.erp_produto_id == 900002)
    assert moto.motivos == (MotivoPendencia.MODELO_INCERTO, MotivoPendencia.MODELO_COM_IMEI)
    assert all(x.erp_produto_id != 900002 for x in leitura.linhas)
    descartados = sum(leitura.descartes.values())
    total = len(leitura.linhas) + len(leitura.pendentes) + descartados + leitura.outra_loja
    assert total == leitura.lidos


def test_laviola_com_regras_padrao_nada_entra_sem_confirmacao() -> None:
    """O erro de 2026-12-15: 1013 descartes. Agora o que parece celular espera a loja."""
    leitura = _laviola().para_loja(None, PADRAO)
    assert leitura.linhas == ()
    assert leitura.pendentes
    assert all(MotivoPendencia.TIPO_NAO_CLASSIFICADO in p.motivos for p in leitura.pendentes)
    assert set(leitura.descartes) <= {MotivoDescarte.NAO_E_CELULAR, MotivoDescarte.SEM_PRECO}


# --- vistos ---


def test_vistos_contam_tipos_e_disponibilidades_da_loja() -> None:
    leitura = _laviola().para_loja(None, PADRAO)
    assert leitura.vistos is not None
    tipos = {t.texto: t for t in leitura.vistos.tipos}
    assert {"ANDROID", "IOS"} <= set(tipos)
    assert tipos["IOS"].quantidade >= 1
    assert tipos["IOS"].parecem_celular >= 1
    disponibilidades = {d.texto: d for d in leitura.vistos.disponibilidades}
    assert "DISPONÍVEL." in disponibilidades
    soma = sum(t.quantidade for t in leitura.vistos.tipos)
    assert soma <= leitura.lidos
    assert [t.quantidade for t in leitura.vistos.tipos] == sorted(
        (t.quantidade for t in leitura.vistos.tipos), reverse=True
    )


def test_vistos_exemplos_sao_ate_tres_e_sem_numeros_longos() -> None:
    leitura = _laviola().para_loja(None, PADRAO)
    assert leitura.vistos is not None
    exemplos = [e for t in leitura.vistos.tipos for e in t.exemplos]
    assert exemplos
    assert all(len(t.exemplos) <= 3 for t in leitura.vistos.tipos)
    assert not any(
        any(parte.isdigit() and len(parte) >= 8 for parte in e.split()) for e in exemplos
    )
    assert not any("350000000" in e for e in exemplos)


def test_vistos_juntam_escritas_do_mesmo_texto_e_so_contam_a_loja() -> None:
    itens = [
        item(1, tipo="Celular", obs="Loja A"),
        item(2, tipo="CELULAR", obs="Loja A | vitrine"),
        item(3, tipo="Tablet", obs="Loja A", modelo="IPAD", marca_id=999),
        item(4, tipo="Games", obs="Loja B"),
        item(5, disponibilidade="Reservado", obs="Loja A"),
    ]
    leitura = _inventario(*itens).para_loja("Loja A", PADRAO)

    assert leitura.vistos is not None
    tipos = {t.texto: t.quantidade for t in leitura.vistos.tipos}
    assert tipos == {"Celular": 3, "Tablet": 1}
    assert "Games" not in tipos
    disponibilidades = {d.texto: d.quantidade for d in leitura.vistos.disponibilidades}
    assert disponibilidades == {"Disponível para venda": 3, "Reservado": 1}


def test_vistos_existem_mesmo_sem_nenhum_item() -> None:
    leitura = _inventario().para_loja(None, PADRAO)
    assert leitura.vistos is not None
    assert (leitura.vistos.tipos, leitura.vistos.disponibilidades) == ((), ())


# --- importados (EQ-315, spec 049) ---


def test_vistos_guardam_assinatura_e_chave_do_modelo_de_cada_aparelho_importado() -> None:
    itens = [
        item(1),
        item(2, modelo="GALAXY S24 128GB", marca_id=502, estado="LACRADO", capacidade="128gb"),
        item(3, quantidade=0),  # descartado: nao e importado
        item(4, modelo="CAPA 77", tipo="Android"),  # nao entra no estoque: nao e importado
    ]
    inventario = _inventario(*itens)

    leitura = inventario.para_loja(None, PADRAO)

    assert leitura.vistos is not None
    crus = {x["id"]: x for x in itens}
    esperado = {}
    for erp_id, modelo in ((1, "IPHONE 15 PRO"), (2, "GALAXY S24 128GB")):
        traduzido = item_cadastro(crus[erp_id], inventario.marcas)
        assert traduzido is not None
        esperado[erp_id] = ImportadoVisto(assinatura(traduzido), chave_modelo(modelo))
    assert leitura.vistos.importados == esperado
    assert leitura.vistos.importados[2].chave_modelo == "galaxy s24"


def test_vistos_importados_acompanham_as_linhas_da_laviola() -> None:
    leitura = _laviola().para_loja(None, _regras_laviola())
    assert leitura.vistos is not None
    assert set(leitura.vistos.importados) == {x.erp_produto_id for x in leitura.linhas}
