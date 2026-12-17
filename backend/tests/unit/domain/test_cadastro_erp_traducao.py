"""Traducao do item do ERP pelas regras da loja (spec 042, T2): aparelho, pendente ou descarte."""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app.domain.cadastro_erp import (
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
    RegrasCadastroErp,
    VoltarParaFila,
)
from app.domain.cadastro_erp_traducao import (
    aplicar_decisao,
    assinatura,
    capacidade_da_descricao,
    chave_modelo,
    chave_modelo_do_item,
    estado_da_descricao,
    marca_do_nome,
    modelo_limpo,
    normalizar_texto,
    parece_celular,
    sem_marca_no_inicio,
    tem_identificador,
    traduzir,
)
from app.domain.estoque import Condicao
from app.domain.oferta import MotivoDescarte
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

FIXTURE = Path(__file__).parents[2] / "fixtures" / "mercadophone" / "laviola_2026_12_15.json"


def _dinheiro(valor: Any) -> Dinheiro | None:
    return None if valor is None else Dinheiro.de(Decimal(str(valor)))


def _item_da_laviola(bruto: dict[str, Any], marcas: dict[int, str]) -> ItemCadastro:
    """Conversao minima do item cru do Mercado Phone (a oficial e do adaptador, EQ-303)."""
    return ItemCadastro(
        erp_produto_id=bruto["id"],
        sku=bruto.get("sku") or f"MP-{bruto['id']}",
        tipo=bruto.get("tipoProdutoDescricao"),
        acessorio=bool(bruto.get("snAcessorio")),
        peca=bool(bruto.get("snPeca")),
        servico=bool(bruto.get("snServico")),
        disponibilidade=bruto.get("disponibilidade"),
        quantidade=int(bruto.get("quantidade") or 0),
        preco=_dinheiro(bruto.get("valorVenda")),
        modelo_texto=bruto.get("aparelhoDescricao"),
        descricao=bruto.get("descricao"),
        marca=marcas.get(bruto["marcaId"]) if bruto.get("marcaId") is not None else None,
        estado_texto=None,
        estado_id=bruto.get("estadoProdutoId"),
        capacidade_texto=None,
        capacidade_id=bruto.get("gbId"),
        cor_texto=None,
        bateria_pct=None,
        tem_imei=bool(bruto.get("imei")),
    )


def _laviola() -> list[ItemCadastro]:
    dados = json.loads(FIXTURE.read_text(encoding="utf-8"))
    marcas = {int(k): v for k, v in dados["marcas"].items()}
    return [_item_da_laviola(bruto, marcas) for bruto in dados["itens"]]


def _por_id(itens: list[ItemCadastro], erp_id: int) -> ItemCadastro:
    return next(i for i in itens if i.erp_produto_id == erp_id)


def _regras_laviola() -> RegrasCadastroErp:
    return replace(
        RegrasCadastroErp.padrao(),
        tipos_celular=frozenset({"android", "ios"}),
        disponiveis=frozenset({"disponivel.", "disponivel para venda"}),
    )


def _item(**campos: Any) -> ItemCadastro:
    """Item de uma loja que cadastra do jeito 'certo' (tipo Celular, campos preenchidos)."""
    base: dict[str, Any] = {
        "erp_produto_id": 1,
        "sku": "MP-1",
        "tipo": "Celular",
        "acessorio": False,
        "peca": False,
        "servico": False,
        "disponibilidade": "Disponível para venda",
        "quantidade": 1,
        "preco": Dinheiro.de(Decimal("1500")),
        "modelo_texto": "GALAXY A07 4G",
        "descricao": None,
        "marca": "Samsung",
        "estado_texto": "SEMINOVO",
        "estado_id": None,
        "capacidade_texto": "128gb",
        "capacidade_id": None,
        "cor_texto": "preto",
        "bateria_pct": 86,
        "tem_imei": True,
    }
    base.update(campos)
    return ItemCadastro(**base)


# --- Laviola (caso real de 2026-12-15) ---


def test_regressao_laviola_2026_12_15() -> None:
    """Caso de 2026-12-15: a Laviola cadastra tipo ANDROID/IOS e disponibilidade "DISPONIVEL.".

    Com as regras padrao (so "celular" e "disponivel para venda") nada pode virar aparelho: antes
    do cadastro por loja, os 1013 itens eram descartados como "nao e celular" e a IA nao tinha
    estoque. Agora o que parece celular espera confirmacao (nunca entra sem regra) e o resto
    (garrafa, capa, carregador, videogame) some em silencio.
    """
    itens = _laviola()
    resultados = [traduzir(item, RegrasCadastroErp.padrao()) for item in itens]
    assert len(resultados) == 105
    assert not any(isinstance(r, AparelhoTraduzido) for r in resultados)
    pendentes = [r for r in resultados if isinstance(r, Pendente)]
    assert pendentes, "os celulares da Laviola precisam esperar a confirmacao da loja"
    assert all(MotivoPendencia.TIPO_NAO_CLASSIFICADO in p.motivos for p in pendentes)
    descartes = [r for r in resultados if isinstance(r, Descartado)]
    assert {d.motivo for d in descartes} <= {MotivoDescarte.NAO_E_CELULAR, MotivoDescarte.SEM_PRECO}
    garrafa = next(i for i in itens if i.modelo_texto == "GARRAFA FEMI 500ML")
    assert traduzir(garrafa, RegrasCadastroErp.padrao()) == Descartado(
        garrafa.sku, MotivoDescarte.NAO_E_CELULAR, garrafa.erp_produto_id
    )


def test_laviola_com_regras() -> None:
    """Com ANDROID/IOS como celular e as duas escritas de "disponivel" a venda."""
    itens = _laviola()
    regras = _regras_laviola()

    iphone = traduzir(_por_id(itens, 900000), regras)
    assert isinstance(iphone, AparelhoTraduzido)
    assert iphone.modelo == ModeloAparelho.de("iPhone 13")
    assert iphone.capacidade == Capacidade("128GB")
    assert iphone.condicao is Condicao.NOVO
    assert iphone.preco == Dinheiro.de(Decimal("3850"))

    moto = traduzir(_por_id(itens, 900002), regras)
    assert isinstance(moto, Pendente)
    assert moto.motivos == (MotivoPendencia.MODELO_INCERTO, MotivoPendencia.MODELO_COM_IMEI)
    assert moto.parcial.capacidade == Capacidade("64GB")
    assert moto.parcial.condicao is Condicao.SEMINOVO
    assert moto.parcial.marca == "MOTOROLA"
    assert moto.parcial.modelo is None

    resultados = [traduzir(i, regras) for i in itens]
    assert sum(isinstance(r, AparelhoTraduzido) for r in resultados) > 10
    assert any(isinstance(r, Pendente) for r in resultados)


def test_confirmar_o_moto_vale_para_o_outro_moto_igual() -> None:
    itens = _laviola()
    regras = _regras_laviola()
    moto64 = _por_id(itens, 900002)
    regras2 = aplicar_decisao(
        regras,
        Confirmar(
            erp_produto_id=900002,
            modelo="Moto G6 Plus",
            marca="Motorola",
            capacidade=Capacidade("64GB"),
            condicao=Condicao.SEMINOVO,
            cor=None,
        ),
        moto64,
    )
    confirmado = traduzir(moto64, regras2)
    assert isinstance(confirmado, AparelhoTraduzido)
    assert confirmado.modelo == ModeloAparelho.de("Moto G6 Plus", "Motorola")
    assert confirmado.capacidade == Capacidade("64GB")

    outro = replace(
        moto64,
        erp_produto_id=900099,
        sku="MP-900099",
        modelo_texto="MOTOROLA G6 PLUS 128GB SEMINOVO - IMEI 350000000000099",
        descricao="4331999 - MOTOROLA G6 PLUS 128GB SEMINOVO - IMEI 350000000000098 - "
        "128GB -  Estado: SEMINOVO",
        capacidade_id=None,
    )
    assert isinstance(traduzir(outro, regras), Pendente)
    traduzido = traduzir(outro, regras2)
    assert isinstance(traduzido, AparelhoTraduzido)
    assert traduzido.capacidade == Capacidade("128GB")
    assert traduzido.condicao is Condicao.SEMINOVO
    assert traduzido.modelo.nome == "Moto G6 Plus"


# --- Capacidade, estado, chave e marca ---


def test_capacidade_da_descricao_ignora_ram_e_exige_um_valor_so() -> None:
    assert capacidade_da_descricao("LG K61 128GB 4GB RAM AZUL SEMINOVO") == Capacidade("128GB")
    assert capacidade_da_descricao("MOTO G7 PLAY 2GB RAM 32GB ROM") == Capacidade("32GB")
    assert capacidade_da_descricao("A10 RAM 3GB 64GB") == Capacidade("64GB")
    assert capacidade_da_descricao("IPHONE 15 PRO 1TB") == Capacidade("1TB")
    assert capacidade_da_descricao("MOTO G6 64GB - 64GB") == Capacidade("64GB")
    assert capacidade_da_descricao("MOTO G6 64GB 128GB") is None
    assert capacidade_da_descricao("MOTO G6 4GB RAM") is None
    assert capacidade_da_descricao("MOTO G6") is None


def test_estado_da_descricao() -> None:
    assert estado_da_descricao("IPHONE 13 - 128GB - Estado: NOVO - IMEI: 35") is Condicao.NOVO
    assert estado_da_descricao("A21S Estado: SEMI NOVO") is Condicao.SEMINOVO
    assert estado_da_descricao("MOTO G6 64GB SEMINOVO") is Condicao.SEMINOVO
    assert estado_da_descricao("MOTO G6 LACRADO") is Condicao.NOVO
    assert estado_da_descricao("MOTO G6 NOVO OU SEMINOVO") is None
    assert estado_da_descricao("MOTO G6") is None


def test_chaves_do_modelo() -> None:
    g6_64 = chave_modelo("MOTOROLA G6 PLUS 64GB SEMINOVO - IMEI 350000000000006")
    g6_128 = chave_modelo("Motorola G6 Plus 128GB seminovo - IMEI 350000000000099")
    assert g6_64 == g6_128 == "motorola g6 plus"
    assert chave_modelo("MOTO G6") != chave_modelo("MOTO G6 PLUS")
    assert chave_modelo("MOTOROLA G7 PLAY AZUL 2GB RAM 32GB ROM SEMINOVO - IMEI 35000") == (
        "motorola g7 play"
    )
    assert chave_modelo("Redmi 10C - 128GB - Estado: SEMINOVO - IMEI: 350000000000011") == (
        "redmi 10c"
    )


def test_marca_do_nome_e_celular_pelo_nome() -> None:
    assert marca_do_nome("MOTO G6") == "Motorola"
    assert marca_do_nome("Galaxy A07") == "Samsung"
    assert marca_do_nome("REDMI NOTE 13") == "Xiaomi"
    assert marca_do_nome("POCO X5 5G") == "Xiaomi"
    assert marca_do_nome("IPHONE 12") == "Apple"
    assert marca_do_nome("LG K61") == "LG"
    assert marca_do_nome("NOTE 10S") is None
    assert marca_do_nome("MOTORISTA") is None


def test_modelo_limpo() -> None:
    assert modelo_limpo("GALAXY A07 4G")
    assert modelo_limpo("A21S")
    assert modelo_limpo("POCO X5 5G")
    assert not modelo_limpo("MOTO G6 PLUS 64GB")
    assert not modelo_limpo("MOTO G6 SEMINOVO")
    assert not modelo_limpo("MOTO G6 IMEI 350000000000001")
    assert not modelo_limpo("MOTO G6 350000000000001")
    assert not modelo_limpo("MOTO G7 4GB RAM")
    assert not modelo_limpo("MOTO G7 ROM")
    assert not modelo_limpo("")


def test_parece_celular() -> None:
    assert parece_celular(_item(tipo="XYZ", modelo_texto="NOTE 10S", tem_imei=True))
    assert parece_celular(_item(tipo="XYZ", modelo_texto="MOTO G6", tem_imei=False))
    assert parece_celular(_item(tipo="XYZ", modelo_texto="IPHONE 15", tem_imei=False))
    assert not parece_celular(
        _item(tipo="XYZ", modelo_texto="CAPA ANTIQUEDA MOTO C", tem_imei=False)
    )
    assert not parece_celular(_item(tipo="XYZ", modelo_texto="GARRAFA FEMI", tem_imei=False))


# --- Tipo, disponibilidade, preco ---


def test_tipo_desconhecido_com_imei_vira_tipo_nao_classificado() -> None:
    resultado = traduzir(_item(tipo="SMARTPHONES", modelo_texto="NOTE 10S"), _regras_laviola())
    assert isinstance(resultado, Pendente)
    assert resultado.motivos == (MotivoPendencia.TIPO_NAO_CLASSIFICADO,)


def test_tipo_desconhecido_sem_sinal_de_celular_descarta_em_silencio() -> None:
    resultado = traduzir(
        _item(tipo="BRINQUEDOS", modelo_texto="CARRINHO", marca=None, tem_imei=False),
        RegrasCadastroErp.padrao(),
    )
    assert resultado == Descartado("MP-1", MotivoDescarte.NAO_E_CELULAR, 1)


def test_tipo_fora_descarta_mesmo_parecendo_celular() -> None:
    regras = replace(RegrasCadastroErp.padrao(), tipos_fora=frozenset({"sucata"}))
    resultado = traduzir(_item(tipo="SUCATA"), regras)
    assert resultado == Descartado("MP-1", MotivoDescarte.NAO_E_CELULAR, 1)


def test_acessorio_peca_e_servico_descartam() -> None:
    for campo in ("acessorio", "peca", "servico"):
        resultado = traduzir(_item(**{campo: True}), RegrasCadastroErp.padrao())
        assert resultado == Descartado("MP-1", MotivoDescarte.NAO_E_CELULAR, 1)


def test_disponibilidade_nova_vira_pendencia_e_indisponivel_descarta() -> None:
    resultado = traduzir(_item(disponibilidade="EM TRANSITO"), RegrasCadastroErp.padrao())
    assert isinstance(resultado, Pendente)
    assert resultado.motivos == (MotivoPendencia.DISPONIBILIDADE_NAO_CLASSIFICADA,)

    regras = replace(RegrasCadastroErp.padrao(), indisponiveis=frozenset({"em transito"}))
    assert traduzir(_item(disponibilidade="EM TRÂNSITO"), regras) == Descartado(
        "MP-1", MotivoDescarte.INDISPONIVEL, 1
    )
    assert traduzir(_item(disponibilidade=None), RegrasCadastroErp.padrao()) == Descartado(
        "MP-1", MotivoDescarte.INDISPONIVEL, 1
    )


def test_sem_quantidade_e_sem_preco_descartam_antes_de_qualquer_pendencia() -> None:
    regras = RegrasCadastroErp.padrao()
    desconhecido = {"tipo": "ANDROID", "disponibilidade": "DISPONÍVEL."}
    assert traduzir(_item(quantidade=0, **desconhecido), regras) == Descartado(
        "MP-1", MotivoDescarte.SEM_QUANTIDADE, 1
    )
    for preco in (None, Dinheiro.zero(), Dinheiro.de(Decimal("0.01"))):
        assert traduzir(_item(preco=preco, **desconhecido), regras) == Descartado(
            "MP-1", MotivoDescarte.SEM_PRECO, 1
        )
    assert isinstance(
        traduzir(_item(preco=Dinheiro.de(Decimal("0.02"))), regras), AparelhoTraduzido
    )


# --- Ignorados e correcoes ---


def test_ignorado_nao_volta() -> None:
    regras = replace(RegrasCadastroErp.padrao(), ignorados=frozenset({1}))
    assert traduzir(_item(), regras) == Descartado("MP-1", MotivoDescarte.NAO_E_CELULAR, 1)


def test_correcao_vale_so_com_a_assinatura_do_item() -> None:
    item = _item(modelo_texto="A21S", marca=None, capacidade_texto=None, estado_texto=None)
    sem_correcao = traduzir(item, RegrasCadastroErp.padrao())
    assert isinstance(sem_correcao, Pendente)
    assert set(sem_correcao.motivos) == {
        MotivoPendencia.MODELO_INCERTO,
        MotivoPendencia.MARCA_INCERTA,
        MotivoPendencia.CAPACIDADE_INCERTA,
        MotivoPendencia.ESTADO_INCERTO,
    }

    correcao = CorrecaoItem(
        modelo="Galaxy A21s",
        marca="Samsung",
        capacidade=Capacidade("64GB"),
        condicao=Condicao.SEMINOVO,
        cor="Azul",
        assinatura=assinatura(item),
    )
    com = replace(RegrasCadastroErp.padrao(), correcoes={1: correcao})
    corrigido = traduzir(item, com)
    assert isinstance(corrigido, AparelhoTraduzido)
    assert corrigido.modelo == ModeloAparelho.de("Galaxy A21s", "Samsung")
    assert corrigido.capacidade == Capacidade("64GB")
    assert corrigido.condicao is Condicao.SEMINOVO
    assert corrigido.cor == "Azul"

    # o item do ERP mudou depois da correcao: a correcao antiga deixa de valer
    mudou = replace(item, modelo_texto="A21S EDICAO NOVA")
    assert isinstance(traduzir(mudou, com), Pendente)
    # correcao sem assinatura vale sempre
    sem_assinatura = replace(correcao, assinatura=None)
    com2 = replace(RegrasCadastroErp.padrao(), correcoes={1: sem_assinatura})
    assert isinstance(traduzir(mudou, com2), AparelhoTraduzido)


def test_assinatura_muda_com_o_que_a_traducao_le_e_nao_com_preco_ou_quantidade() -> None:
    item = _item()
    assert assinatura(item) == assinatura(replace(item))
    assert len(assinatura(item)) == 64
    assert assinatura(item) != assinatura(replace(item, modelo_texto="GALAXY A07 5G"))
    assert assinatura(item) != assinatura(replace(item, descricao="outra"))
    assert assinatura(item) != assinatura(replace(item, tipo="Outro"))
    assert assinatura(item) == assinatura(replace(item, preco=Dinheiro.de(Decimal("9"))))
    assert assinatura(item) == assinatura(replace(item, quantidade=7))


# --- Equivalencia com o mapeamento antigo (loja demo) ---


def test_regras_padrao_reproduzem_o_mapeamento_antigo_da_loja_demo() -> None:
    """Item no formato da loja demo + regras padrao = o que `mapear_item` produzia."""
    resultado = traduzir(_item(), RegrasCadastroErp.padrao())
    assert resultado == AparelhoTraduzido(
        sku="MP-1",
        erp_produto_id=1,
        modelo=ModeloAparelho.de("GALAXY A07 4G", "Samsung"),
        capacidade=Capacidade("128GB"),
        cor="Preto",
        condicao=Condicao.SEMINOVO,
        preco=Dinheiro.de(Decimal("1500")),
        quantidade=1,
        bateria_pct=86,
    )
    iphone = traduzir(
        _item(
            modelo_texto="iPhone 15 Pro",
            marca="Apple",
            estado_texto="LACRADO",
            cor_texto=None,
            bateria_pct=100,
        ),
        RegrasCadastroErp.padrao(),
    )
    assert isinstance(iphone, AparelhoTraduzido)
    assert iphone.modelo == ModeloAparelho.de("iPhone 15 Pro")
    assert iphone.condicao is Condicao.NOVO
    assert iphone.bateria_pct is None  # bateria so vale em seminovo
    assert iphone.cor == "não informada"

    modelo_curto = traduzir(_item(modelo_texto="A21S"), RegrasCadastroErp.padrao())
    assert isinstance(modelo_curto, AparelhoTraduzido)
    assert modelo_curto.modelo == ModeloAparelho.de("A21S", "Samsung")


def test_capacidade_e_estado_pelos_ids_aprendidos() -> None:
    regras = replace(
        RegrasCadastroErp.padrao(),
        estados={23856: Condicao.SEMINOVO},
        capacidades={40803: Capacidade("128GB")},
    )
    item = _item(estado_texto=None, capacidade_texto=None, estado_id=23856, capacidade_id=40803)
    resultado = traduzir(item, regras)
    assert isinstance(resultado, AparelhoTraduzido)
    assert resultado.condicao is Condicao.SEMINOVO
    assert resultado.capacidade == Capacidade("128GB")
    sem = traduzir(item, RegrasCadastroErp.padrao())
    assert isinstance(sem, Pendente)
    assert set(sem.motivos) == {MotivoPendencia.CAPACIDADE_INCERTA, MotivoPendencia.ESTADO_INCERTO}


def test_capacidade_incerta_quando_a_descricao_traz_dois_valores() -> None:
    item = _item(capacidade_texto=None, descricao="X - 64GB 128GB", modelo_texto="A21S")
    resultado = traduzir(item, RegrasCadastroErp.padrao())
    assert isinstance(resultado, Pendente)
    assert MotivoPendencia.CAPACIDADE_INCERTA in resultado.motivos
    assert resultado.parcial.capacidade is None


def test_motivos_ordenados_sem_repeticao() -> None:
    item = _item(
        tipo="XYZ",
        disponibilidade="??",
        modelo_texto="MOTO 64GB",
        marca=None,
        estado_texto=None,
        capacidade_texto=None,
    )
    resultado = traduzir(item, RegrasCadastroErp.padrao())
    assert isinstance(resultado, Pendente)
    assert resultado.motivos == (
        MotivoPendencia.TIPO_NAO_CLASSIFICADO,
        MotivoPendencia.DISPONIBILIDADE_NAO_CLASSIFICADA,
        MotivoPendencia.MODELO_INCERTO,
        MotivoPendencia.ESTADO_INCERTO,
    )
    assert resultado.assinatura == assinatura(item)
    assert resultado.item == item
    assert resultado.parcial.marca == "Motorola"
    assert resultado.parcial.capacidade == Capacidade("64GB")


def test_cor_da_descricao_quando_o_erp_nao_manda() -> None:
    item = _item(cor_texto=None, descricao="G6 - AZUL - 128GB")
    resultado = traduzir(item, RegrasCadastroErp.padrao())
    assert isinstance(resultado, AparelhoTraduzido)
    assert resultado.cor == "Azul"


# --- aplicar_decisao ---


def test_normalizar_texto() -> None:
    assert normalizar_texto("  DISPONÍVEL.  ") == "disponivel."
    assert normalizar_texto("Disponível   para  Venda") == "disponivel para venda"


def test_classificar_tipo_e_disponibilidade_movem_entre_conjuntos() -> None:
    regras = RegrasCadastroErp.padrao()
    r1 = aplicar_decisao(regras, ClassificarTipo("ANDROID ", celular=True), None)
    assert "android" in r1.tipos_celular and "android" not in r1.tipos_fora
    r2 = aplicar_decisao(r1, ClassificarTipo("Android", celular=False), None)
    assert "android" in r2.tipos_fora and "android" not in r2.tipos_celular
    assert regras == RegrasCadastroErp.padrao()  # puro: nao mexe na entrada

    r3 = aplicar_decisao(regras, ClassificarDisponibilidade("DISPONÍVEL.", a_venda=True), None)
    assert "disponivel." in r3.disponiveis
    r4 = aplicar_decisao(r3, ClassificarDisponibilidade("disponivel.", a_venda=False), None)
    assert "disponivel." in r4.indisponiveis and "disponivel." not in r4.disponiveis


def test_nao_e_celular_e_voltar_para_fila() -> None:
    regras = aplicar_decisao(RegrasCadastroErp.padrao(), NaoECelular(5), None)
    assert 5 in regras.ignorados
    assert 5 not in aplicar_decisao(regras, VoltarParaFila(5), None).ignorados


def test_confirmar_grava_modelo_estado_capacidade_e_correcao() -> None:
    item = _item(
        erp_produto_id=7,
        modelo_texto="MOTO G6 PLUS 64GB SEMINOVO - IMEI 350000000000001",
        marca=None,
        estado_texto=None,
        estado_id=23856,
        capacidade_texto=None,
        capacidade_id=40801,
    )
    decisao = Confirmar(7, "Moto G6 Plus", "Motorola", Capacidade("64GB"), Condicao.SEMINOVO, None)
    regras = aplicar_decisao(RegrasCadastroErp.padrao(), decisao, item)
    assert regras.modelos["moto g6 plus"] == ModeloDaLoja("Moto G6 Plus", "Motorola")
    assert regras.estados[23856] is Condicao.SEMINOVO
    assert regras.capacidades[40801] == Capacidade("64GB")
    assert regras.correcoes[7] == CorrecaoItem(
        modelo="Moto G6 Plus",
        marca="Motorola",
        capacidade=Capacidade("64GB"),
        condicao=Condicao.SEMINOVO,
        cor=None,
        assinatura=assinatura(item),
    )


def test_confirmar_nao_aprende_id_quando_o_item_ja_traz_o_texto() -> None:
    item = _item(erp_produto_id=7, estado_id=23856, capacidade_id=40801)
    decisao = Confirmar(7, "Galaxy A07", "Samsung", Capacidade("128GB"), Condicao.SEMINOVO, "Preto")
    regras = aplicar_decisao(RegrasCadastroErp.padrao(), decisao, item)
    assert regras.estados == {}
    assert regras.capacidades == {}


def test_corrigir_grava_correcao_e_atualiza_o_modelo_mais_recente() -> None:
    item = _item(erp_produto_id=9, modelo_texto="MOTO G6 PLUS 64GB")
    antiga = replace(
        RegrasCadastroErp.padrao(), modelos={"moto g6 plus": ModeloDaLoja("G6", "Motorola")}
    )
    correcao = CorrecaoItem(modelo="Moto G6 Plus", marca="Motorola", cor="Azul")
    regras = aplicar_decisao(antiga, Corrigir(9, correcao), item)
    assert regras.correcoes[9] == replace(correcao, assinatura=assinatura(item))
    assert regras.modelos["moto g6 plus"] == ModeloDaLoja("Moto G6 Plus", "Motorola")
    # sem modelo e marca na correcao, nao mexe em `modelos`
    so_cor = aplicar_decisao(antiga, Corrigir(9, CorrecaoItem(cor="Rosa")), item)
    assert so_cor.modelos == antiga.modelos


# --- spec 049: nomes dos ignorados, "voltar para a fila" e correcao de importado ---


def test_nao_e_celular_guarda_a_descricao_sem_numeros_longos() -> None:
    item = _item(
        erp_produto_id=5,
        modelo_texto="CAPINHA 123",
        descricao="CAPINHA MOTO G6 IMEI 350000000000001 azul",
    )
    regras = aplicar_decisao(RegrasCadastroErp.padrao(), NaoECelular(5), item)
    assert regras.ignorados == {5}
    assert regras.nomes_ignorados == {5: "CAPINHA MOTO G6 IMEI azul"}


def test_nao_e_celular_sem_descricao_usa_o_texto_do_modelo() -> None:
    item = _item(erp_produto_id=5, modelo_texto="CARREGADOR 20W", descricao=None)
    regras = aplicar_decisao(RegrasCadastroErp.padrao(), NaoECelular(5), item)
    assert regras.nomes_ignorados == {5: "CARREGADOR 20W"}


def test_nao_e_celular_sem_o_item_ignora_mas_nao_guarda_nome() -> None:
    regras = aplicar_decisao(RegrasCadastroErp.padrao(), NaoECelular(5), None)
    assert regras.ignorados == {5}
    assert regras.nomes_ignorados == {}


def test_voltar_para_fila_tira_o_nome_tambem() -> None:
    item = _item(erp_produto_id=5, modelo_texto="CARREGADOR 20W")
    regras = aplicar_decisao(RegrasCadastroErp.padrao(), NaoECelular(5), item)
    outra = aplicar_decisao(regras, NaoECelular(6), _item(erp_produto_id=6, modelo_texto="FONE"))
    volta = aplicar_decisao(outra, VoltarParaFila(5), None)
    assert volta.ignorados == {6}
    assert volta.nomes_ignorados == {6: "FONE"}


def test_regras_padrao_nao_tem_nomes_ignorados() -> None:
    assert RegrasCadastroErp.padrao().nomes_ignorados == {}


def test_chave_modelo_do_item_usa_o_texto_do_modelo() -> None:
    assert chave_modelo_do_item(_item(modelo_texto="GALAXY A07 4G 128GB PRETO")) == chave_modelo(
        "GALAXY A07 4G 128GB PRETO"
    )
    assert chave_modelo_do_item(_item(modelo_texto=None, descricao="MOTO G6 64GB")) == "moto g6"
    assert chave_modelo_do_item(_item(modelo_texto=None, descricao=None)) is None


def test_corrigir_sem_item_aprende_o_modelo_pela_chave_informada() -> None:
    """Importado ja no estoque (sem pendente): a chave vem dos `vistos` da sincronizacao."""
    correcao = CorrecaoItem(modelo="Galaxy A07 Plus", marca="Samsung", assinatura="s" * 64)
    regras = aplicar_decisao(
        RegrasCadastroErp.padrao(), Corrigir(9, correcao, chave_modelo="galaxy a07 4g"), None
    )
    assert regras.correcoes[9] == correcao
    assert regras.modelos["galaxy a07 4g"] == ModeloDaLoja("Galaxy A07 Plus", "Samsung")


def test_corrigir_sem_item_so_aprende_o_modelo_com_modelo_e_marca() -> None:
    so_modelo = Corrigir(9, CorrecaoItem(modelo="Galaxy A07 Plus"), chave_modelo="galaxy a07 4g")
    assert aplicar_decisao(RegrasCadastroErp.padrao(), so_modelo, None).modelos == {}
    sem_chave = Corrigir(9, CorrecaoItem(modelo="Galaxy A07 Plus", marca="Samsung"))
    assert aplicar_decisao(RegrasCadastroErp.padrao(), sem_chave, None).modelos == {}


# --- IMEI no nome e marca no comeco do nome (spec 055, EQ-425) ---


def test_laviola_g6_plus_com_imei_no_nome_fica_pendente() -> None:
    """Caso de 2026-12-17 (Laviola): o aparelho 4331237 entrou no estoque como "Motorola G6 Plus
    64Gb Seminovo - Imei <15 digitos>". Estado e capacidade vem em campo proprio, e o texto do
    ERP virava o nome do modelo sem conferencia. IMEI fictico (o real nao entra no repositorio)."""
    item = _item(
        erp_produto_id=4331237,
        sku="MP-4331237",
        modelo_texto=None,
        descricao="Motorola G6 Plus 64Gb Seminovo - Imei 351880098871254",
        marca="Motorola",
        estado_texto="SEMINOVO",
        capacidade_texto="64gb",
        cor_texto=None,
    )
    resultado = traduzir(item, RegrasCadastroErp.padrao())
    assert isinstance(resultado, Pendente)
    assert MotivoPendencia.MODELO_COM_IMEI in resultado.motivos
    assert MotivoPendencia.MODELO_INCERTO in resultado.motivos
    assert resultado.parcial.modelo is None


@pytest.mark.parametrize(
    "texto",
    [
        "IPHONE 12 - GREEN - 64GB - IMEI: - IMEI 2: - SN: DNPF10HT0DXV",
        "Galaxy A10 SN: R58M123ABCD",
        "Galaxy A10 serial R58M123ABCD",
        "Galaxy A10 351880098871254",
    ],
)
def test_nome_com_sn_ou_imei_vazio_fica_pendente(texto: str) -> None:
    item = _item(modelo_texto=texto, marca="Apple" if "IPHONE" in texto else "Samsung")
    resultado = traduzir(item, RegrasCadastroErp.padrao())
    assert isinstance(resultado, Pendente)
    assert MotivoPendencia.MODELO_COM_IMEI in resultado.motivos
    assert MotivoPendencia.MODELO_INCERTO in resultado.motivos
    # a ordem na tela segue o enum: o motivo novo vai no fim
    assert resultado.motivos[-1] is MotivoPendencia.MODELO_COM_IMEI


@pytest.mark.parametrize(
    ("texto", "marca", "esperado"),
    [
        ("Samsung A17", "Samsung", "A17"),
        ("Motorola G9 Plus", "Motorola", "G9 Plus"),
        ("Realme C55", "Realme", "C55"),
        ("SAMSUNG A17", "Samsung", "A17"),
        ("iPhone 13", "Apple", "iPhone 13"),
        ("Galaxy A10", "Samsung", "Galaxy A10"),
        ("Moto G9", "Motorola", "Moto G9"),
        ("Samsung", "Samsung", "Samsung"),
        ("Samsungx A17", "Samsung", "Samsungx A17"),
    ],
)
def test_sem_marca_no_inicio(texto: str, marca: str, esperado: str) -> None:
    assert sem_marca_no_inicio(texto, marca) == esperado


@pytest.mark.parametrize(
    ("texto", "marca", "esperado"),
    [
        ("Samsung A17", "Samsung", "A17"),
        ("Motorola G9 Plus", "Motorola", "G9 Plus"),
        ("Realme C55", "Realme", "C55"),
        ("iPhone 13", "Apple", "iPhone 13"),
        ("Galaxy A10", "Samsung", "Galaxy A10"),
        ("Moto G9", "Motorola", "Moto G9"),
    ],
)
def test_marca_no_inicio_do_nome_sai(texto: str, marca: str, esperado: str) -> None:
    item = _item(modelo_texto=texto, marca=marca)
    resultado = traduzir(item, RegrasCadastroErp.padrao())
    assert isinstance(resultado, AparelhoTraduzido)
    assert resultado.modelo == ModeloAparelho.de(esperado, marca)


def test_correcao_da_loja_mantem_a_marca_no_nome() -> None:
    item = _item(modelo_texto="A10", marca=None, capacidade_texto=None, estado_texto=None)
    correcao = CorrecaoItem(
        modelo="Samsung A10",
        marca="Samsung",
        capacidade=Capacidade("32GB"),
        condicao=Condicao.SEMINOVO,
        cor="Azul",
    )
    regras = replace(RegrasCadastroErp.padrao(), correcoes={1: correcao})
    resultado = traduzir(item, regras)
    assert isinstance(resultado, AparelhoTraduzido)
    assert resultado.modelo == ModeloAparelho.de("Samsung A10", "Samsung")


def test_regra_aprendida_mantem_a_marca_no_nome() -> None:
    item = _item(modelo_texto="A10 64GB", marca=None)
    regras = replace(
        RegrasCadastroErp.padrao(),
        modelos={chave_modelo("A10 64GB"): ModeloDaLoja("Samsung A10", "Samsung")},
    )
    resultado = traduzir(item, regras)
    assert isinstance(resultado, AparelhoTraduzido)
    assert resultado.modelo == ModeloAparelho.de("Samsung A10", "Samsung")


def test_tem_identificador() -> None:
    assert tem_identificador("Moto G6 Imei 351880098871254")
    assert tem_identificador("IMEI: -")
    assert tem_identificador("iPhone 12 SN: ABC123")
    assert tem_identificador("iPhone 12 serial ABC123")
    assert tem_identificador("Galaxy 12345678")
    assert not tem_identificador("Galaxy A10 64GB")
    assert not tem_identificador("Moto G9 Plus")
    assert not tem_identificador("Redmi Note 12 Pro 5G")
