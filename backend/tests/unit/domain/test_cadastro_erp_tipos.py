"""Tipos do cadastro do ERP por loja (spec 042, T1): so contratos e o padrao, sem logica."""

from dataclasses import FrozenInstanceError, fields
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.domain.cadastro_erp import (
    AlertaErp,
    AparelhoTraduzido,
    ClassificarDisponibilidade,
    ClassificarTipo,
    Confirmar,
    CorrecaoItem,
    Corrigir,
    Descartado,
    ItemCadastro,
    ModeloDaLoja,
    MotivoPendencia,
    NaoECelular,
    Pendente,
    PendenteGuardado,
    RegrasCadastroErp,
    StatusSugestao,
    SugestaoCadastro,
    TextoVisto,
    VistosErp,
    VoltarParaFila,
)
from app.domain.estoque import Condicao
from app.domain.oferta import MotivoDescarte
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho


def _item() -> ItemCadastro:
    return ItemCadastro(
        erp_produto_id=10,
        sku="MP-10",
        tipo="ANDROID",
        acessorio=False,
        peca=False,
        servico=False,
        disponibilidade="DISPONÍVEL.",
        quantidade=1,
        preco=Dinheiro.de(Decimal("999")),
        modelo_texto="MOTO G6",
        descricao=None,
        marca="Motorola",
        estado_texto=None,
        estado_id=None,
        capacidade_texto=None,
        capacidade_id=None,
        cor_texto=None,
        bateria_pct=None,
        tem_imei=True,
    )


def test_regras_padrao_reproduz_o_comportamento_de_hoje() -> None:
    regras = RegrasCadastroErp.padrao()
    assert regras.tipos_celular == frozenset({"celular"})
    assert regras.disponiveis == frozenset({"disponivel para venda"})
    assert regras.tipos_fora == frozenset()
    assert regras.indisponiveis == frozenset()
    assert dict(regras.estados) == {}
    assert dict(regras.capacidades) == {}
    assert dict(regras.modelos) == {}
    assert dict(regras.correcoes) == {}
    assert regras.ignorados == frozenset()


def test_regras_sao_imutaveis() -> None:
    regras = RegrasCadastroErp.padrao()
    with pytest.raises(FrozenInstanceError):
        regras.tipos_celular = frozenset()  # type: ignore[misc]
    with pytest.raises(TypeError):
        regras.estados[1] = Condicao.NOVO  # type: ignore[index]
    with pytest.raises(TypeError):
        regras.modelos["x"] = ModeloDaLoja("x", "y")  # type: ignore[index]


def test_padrao_devolve_instancias_iguais() -> None:
    assert RegrasCadastroErp.padrao() == RegrasCadastroErp.padrao()


def test_item_e_decisoes_sao_imutaveis() -> None:
    item = _item()
    with pytest.raises(FrozenInstanceError):
        item.sku = "outro"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        NaoECelular(erp_produto_id=1).erp_produto_id = 2  # type: ignore[misc]


def test_motivos_e_status_e_alertas_tem_os_valores_do_contrato() -> None:
    assert {m.value for m in MotivoPendencia} == {
        "tipo_nao_classificado",
        "disponibilidade_nao_classificada",
        "modelo_incerto",
        "marca_incerta",
        "capacidade_incerta",
        "estado_incerto",
        "modelo_com_imei",
    }
    assert {s.value for s in StatusSugestao} == {"sugerida", "invalida", "erro", "teto"}
    assert {a.value for a in AlertaErp} == {"nada_importado", "queda_forte", "pendentes_antigos"}


def test_correcao_item_campos_ausentes_nao_corrigem() -> None:
    correcao = CorrecaoItem()
    assert all(getattr(correcao, f.name) is None for f in fields(correcao))


def test_tipos_compostos_e_decisoes_montam() -> None:
    item = _item()
    pendente = Pendente(
        item=item,
        motivos=(MotivoPendencia.MODELO_INCERTO,),
        parcial=CorrecaoItem(capacidade=Capacidade(64)),
        assinatura="a" * 64,
    )
    agora = datetime(2026, 12, 15, tzinfo=UTC)
    guardado = PendenteGuardado(
        pendente=pendente,
        sugestao=SugestaoCadastro("Moto G6", "Motorola", Capacidade(64), Condicao.SEMINOVO, None),
        status_sugestao=StatusSugestao.SUGERIDA,
        criado_em=agora,
        sugerido_em=agora,
    )
    assert guardado.pendente.item.erp_produto_id == 10
    vistos = VistosErp(
        tipos=(TextoVisto("ANDROID", 10, 8, ("MOTO G6",)),),
        disponibilidades=(),
    )
    assert vistos.tipos[0].parecem_celular == 8
    traduzido = AparelhoTraduzido(
        sku="MP-10",
        erp_produto_id=10,
        modelo=ModeloAparelho.de("Moto G6"),
        capacidade=Capacidade(64),
        cor="preto",
        condicao=Condicao.SEMINOVO,
        preco=Dinheiro.de(Decimal("999")),
        quantidade=1,
        bateria_pct=None,
    )
    assert traduzido.quantidade == 1
    assert Descartado("MP-1", MotivoDescarte.NAO_E_CELULAR, None).erp_produto_id is None
    decisoes = [
        Confirmar(10, "Moto G6", "Motorola", Capacidade(64), Condicao.SEMINOVO, None),
        NaoECelular(10),
        VoltarParaFila(10),
        ClassificarTipo("ANDROID", celular=True),
        ClassificarDisponibilidade("disponivel.", a_venda=True),
        Corrigir(10, CorrecaoItem(modelo="Moto G6")),
    ]
    assert len(decisoes) == 6
