"""Regras puras da curadoria do eval (spec 036): concordancia, golden pronto, limite diario."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.domain.eval_curadoria import (
    AlvoMarcacao,
    AlvosTentativa,
    DecisaoCaso,
    Gravidade,
    ItemParaProntidao,
    Marcacao,
    RodadaParaLimite,
    SituacaoCaso,
    SituacaoCuradoria,
    SituacaoRodada,
    TentativaParaProntidao,
    concordancia,
    conta_no_limite,
    golden_pronto,
    inicio_do_dia,
    pode_rodar,
    situacao_curadoria,
    tentativa_revisada,
)

HASH = "sha256:aaa"


def _m(
    item: str = "c1",
    tentativa: int = 1,
    alvo: AlvoMarcacao = AlvoMarcacao.CRITERIO,
    alvo_id: str = "k1",
    concorda: bool = True,
) -> Marcacao:
    return Marcacao(item, tentativa, alvo, alvo_id, concorda, None)


def _decisao(
    caso_id: str, situacao: SituacaoCaso = SituacaoCaso.APROVADO, hash_: str = HASH
) -> DecisaoCaso:
    return DecisaoCaso(caso_id, hash_, situacao, Gravidade.CRITICO, None, None)


# --- concordancia ---------------------------------------------------------------------------


def test_concordancia_sem_marcacao_nao_tem_taxa() -> None:
    assert concordancia([]).taxa is None


def test_concordancia_276_concordo_24_discordo_da_92() -> None:
    marcacoes = [_m(alvo_id=f"k{i}", concorda=i >= 24) for i in range(300)]
    c = concordancia(marcacoes)
    assert (c.concordo, c.discordo, c.taxa) == (276, 24, Decimal("0.92"))


def test_concordancia_9_de_10_da_90() -> None:
    marcacoes = [_m(alvo_id=f"k{i}", concorda=i != 0) for i in range(10)]
    assert concordancia(marcacoes).taxa == Decimal("0.90")


def test_concordancia_arredonda_meio_para_cima_em_2_casas() -> None:
    # 1/8 = 0.125 -> 0.13 (ROUND_HALF_UP, nao o arredondamento do banqueiro)
    marcacoes = [_m(alvo_id=f"k{i}", concorda=i == 0) for i in range(8)]
    assert concordancia(marcacoes).taxa == Decimal("0.13")


def test_checagem_fora_da_concordancia() -> None:
    marcacoes = [
        _m(alvo_id="k1", concorda=True),
        _m(alvo=AlvoMarcacao.CHECAGEM, alvo_id="preco", concorda=False),
    ]
    c = concordancia(marcacoes)
    assert (c.concordo, c.discordo, c.taxa) == (1, 0, Decimal("1.00"))


def test_so_checagens_marcadas_nao_tem_taxa() -> None:
    marcacoes = [_m(alvo=AlvoMarcacao.CHECAGEM, alvo_id="preco", concorda=False)]
    assert concordancia(marcacoes).taxa is None


# --- situacao_curadoria -----------------------------------------------------------------------


def test_situacao_curadoria_sem_decisao_e_pendente() -> None:
    assert situacao_curadoria(None, HASH) is SituacaoCuradoria.PENDENTE


@pytest.mark.parametrize("situacao", list(SituacaoCaso))
def test_situacao_curadoria_com_hash_igual_e_a_decisao(situacao: SituacaoCaso) -> None:
    assert situacao_curadoria(_decisao("c1", situacao), HASH).value == situacao.value


def test_situacao_curadoria_hash_diferente() -> None:
    assert situacao_curadoria(_decisao("c1", hash_="sha256:bbb"), HASH) is (
        SituacaoCuradoria.PENDENTE_MUDOU
    )


# --- tentativa_revisada -----------------------------------------------------------------------


def test_tentativa_revisada() -> None:
    alvos = AlvosTentativa(criterios=("k1", "k2"), checagens=("preco",))
    marcas = [_m(alvo_id="k1"), _m(alvo_id="k2")]
    assert not tentativa_revisada(alvos, marcas)  # falta a checagem
    marcas.append(_m(alvo=AlvoMarcacao.CHECAGEM, alvo_id="preco"))
    assert tentativa_revisada(alvos, marcas)


def test_tentativa_revisada_conta_discordo_como_marcado() -> None:
    alvos = AlvosTentativa(criterios=("k1",))
    assert tentativa_revisada(alvos, [_m(alvo_id="k1", concorda=False)])


def test_tentativa_revisada_alvo_de_outro_tipo_nao_vale() -> None:
    alvos = AlvosTentativa(criterios=("preco",))
    assert not tentativa_revisada(alvos, [_m(alvo=AlvoMarcacao.CHECAGEM, alvo_id="preco")])


def test_tentativa_sem_nada_para_marcar_nao_e_revisada() -> None:
    assert not tentativa_revisada(AlvosTentativa(), [])


# --- golden_pronto ----------------------------------------------------------------------------


def _item(
    item_id: str, *, tipo: str = "caso", valida: bool = True, hash_: str = HASH
) -> ItemParaProntidao:
    alvos = AlvosTentativa(criterios=("k1",), checagens=("preco",))
    return ItemParaProntidao(item_id, tipo, hash_, (TentativaParaProntidao(1, valida, alvos),))


def _revisa(item_id: str, concorda: bool = True) -> list[Marcacao]:
    return [
        _m(item_id, 1, AlvoMarcacao.CRITERIO, "k1", concorda),
        _m(item_id, 1, AlvoMarcacao.CHECAGEM, "preco", True),
    ]


def _cenario(
    n: int = 44, *, aprovados: int | None = None
) -> tuple[list[ItemParaProntidao], dict[str, DecisaoCaso]]:
    itens = [_item(f"c{i}") for i in range(n)]
    ate = n if aprovados is None else aprovados
    return itens, {f"c{i}": _decisao(f"c{i}") for i in range(ate)}


def _marcas_de_todos(n: int, discordos: int = 0) -> list[Marcacao]:
    marcas: list[Marcacao] = []
    for i in range(n):
        marcas += _revisa(f"c{i}", concorda=i >= discordos)
    return marcas


def test_golden_pronto_44_aprovados_e_92_por_cento() -> None:
    itens, decisoes = _cenario(44)
    # 44 criterios marcados: 40 Concordo e 4 Discordo = 0,91
    p = golden_pronto(itens, decisoes, _marcas_de_todos(44, discordos=4))
    assert p.pronto
    assert p.faltas == ()


def test_golden_pronto_43_de_44_aprovados_falta_um_caso() -> None:
    itens, decisoes = _cenario(44, aprovados=43)
    p = golden_pronto(itens, decisoes, _marcas_de_todos(44, discordos=2))
    assert not p.pronto
    assert [f.tipo for f in p.faltas] == ["caso_pendente"]
    assert p.faltas[0].casos == ("c43",)


def test_golden_pronto_concordancia_85_por_cento() -> None:
    itens, decisoes = _cenario(20)
    p = golden_pronto(itens, decisoes, _marcas_de_todos(20, discordos=3))  # 17/20
    assert not p.pronto
    assert [f.tipo for f in p.faltas] == ["concordancia_baixa"]
    assert p.faltas[0].taxa == Decimal("0.85")


def test_golden_pronto_sem_marcacao_falta_concordancia_e_revisao() -> None:
    itens, decisoes = _cenario(2)
    p = golden_pronto(itens, decisoes, [])
    assert [f.tipo for f in p.faltas] == ["caso_sem_revisao", "concordancia_baixa"]
    assert p.faltas[0].casos == ("c0", "c1")
    assert p.faltas[1].taxa is None


def test_golden_pronto_caso_sem_revisao() -> None:
    itens, decisoes = _cenario(3)
    marcas = _revisa("c0") + _revisa("c1")
    p = golden_pronto(itens, decisoes, marcas)
    assert [f.tipo for f in p.faltas] == ["caso_sem_revisao"]
    assert p.faltas[0].casos == ("c2",)


def test_golden_pronto_revisao_parcial_da_tentativa_nao_vale() -> None:
    itens, decisoes = _cenario(1)
    p = golden_pronto(itens, decisoes, [_m("c0", 1, AlvoMarcacao.CRITERIO, "k1")])
    assert [f.tipo for f in p.faltas] == ["caso_sem_revisao"]


def test_golden_pronto_so_tentativa_valida_revisada_vale() -> None:
    alvos = AlvosTentativa(criterios=("k1",), checagens=("preco",))
    item = ItemParaProntidao(
        "c0",
        "caso",
        HASH,
        (TentativaParaProntidao(1, False, alvos), TentativaParaProntidao(2, True, alvos)),
    )
    decisoes = {"c0": _decisao("c0")}
    so_a_invalida = [
        _m("c0", 1, AlvoMarcacao.CRITERIO, "k1"),
        _m("c0", 1, AlvoMarcacao.CHECAGEM, "preco"),
    ]
    assert golden_pronto([item], decisoes, so_a_invalida).faltas[0].tipo == "caso_sem_revisao"
    na_valida = [
        _m("c0", 2, AlvoMarcacao.CRITERIO, "k1"),
        _m("c0", 2, AlvoMarcacao.CHECAGEM, "preco"),
    ]
    assert golden_pronto([item], decisoes, na_valida).pronto


def test_golden_pronto_caso_sem_tentativa_valida_falta_revisao() -> None:
    itens = [_item("c0", valida=False)]
    p = golden_pronto(itens, {"c0": _decisao("c0")}, [])
    assert "caso_sem_revisao" in [f.tipo for f in p.faltas]


def test_golden_pronto_arquivado_fica_fora() -> None:
    itens, decisoes = _cenario(3)
    decisoes["c2"] = _decisao("c2", SituacaoCaso.ARQUIVADO)
    p = golden_pronto(itens, decisoes, _marcas_de_todos(2))
    assert p.pronto


def test_golden_pronto_arquivado_com_hash_antigo_nao_fica_fora() -> None:
    itens, decisoes = _cenario(2)
    decisoes["c1"] = _decisao("c1", SituacaoCaso.ARQUIVADO, hash_="sha256:velho")
    p = golden_pronto(itens, decisoes, _marcas_de_todos(1))
    assert p.faltas[0].tipo == "caso_pendente"
    assert p.faltas[0].casos == ("c1",)


@pytest.mark.parametrize("situacao", [SituacaoCaso.AJUSTAR])
def test_golden_pronto_ajustar_conta_como_pendente(situacao: SituacaoCaso) -> None:
    itens, decisoes = _cenario(1)
    decisoes["c0"] = _decisao("c0", situacao)
    p = golden_pronto(itens, decisoes, _revisa("c0"))
    assert p.faltas[0].tipo == "caso_pendente"


def test_golden_pronto_hash_diferente_conta_como_pendente() -> None:
    itens = [_item("c0", hash_="sha256:novo")]
    p = golden_pronto(itens, {"c0": _decisao("c0")}, _revisa("c0"))
    assert p.faltas[0].tipo == "caso_pendente"


def test_golden_pronto_ignora_a_fumaca() -> None:
    itens, decisoes = _cenario(1)
    itens.append(_item("fumaca_1", tipo="fumaca"))
    assert golden_pronto(itens, decisoes, _revisa("c0")).pronto


def test_golden_pronto_sem_rodada() -> None:
    p = golden_pronto(None, {}, [])
    assert not p.pronto
    assert [f.tipo for f in p.faltas] == ["sem_rodada"]


# --- limite de rodadas --------------------------------------------------------------------------


def _r(situacao: SituacaoRodada, custo: str = "0.27") -> RodadaParaLimite:
    return RodadaParaLimite(situacao, Decimal(custo))


def test_pode_rodar_sem_nada() -> None:
    assert pode_rodar([], em_andamento=False).pode


def test_pode_rodar_em_andamento() -> None:
    p = pode_rodar([], em_andamento=True)
    assert (p.pode, p.motivo) == (False, "em_andamento")


def test_pode_rodar_limite_diario() -> None:
    rodadas = [_r(SituacaoRodada.CONCLUIDA)] * 3
    p = pode_rodar(rodadas, em_andamento=False)
    assert (p.pode, p.motivo) == (False, "limite_diario")


def test_pode_rodar_duas_rodadas_ainda_pode() -> None:
    assert pode_rodar([_r(SituacaoRodada.CONCLUIDA)] * 2, em_andamento=False).pode


def test_pode_rodar_falha_sem_custo_nao_conta() -> None:
    rodadas = [_r(SituacaoRodada.CONCLUIDA)] * 2 + [_r(SituacaoRodada.FALHOU, "0")] * 5
    assert pode_rodar(rodadas, em_andamento=False).pode


def test_pode_rodar_falha_com_custo_conta() -> None:
    rodadas = [_r(SituacaoRodada.CONCLUIDA)] * 2 + [_r(SituacaoRodada.FALHOU, "0.10")]
    assert pode_rodar(rodadas, em_andamento=False).motivo == "limite_diario"


def test_em_andamento_vale_mais_que_o_limite() -> None:
    rodadas = [_r(SituacaoRodada.CONCLUIDA)] * 3
    assert pode_rodar(rodadas, em_andamento=True).motivo == "em_andamento"


def test_conta_no_limite() -> None:
    assert not conta_no_limite(SituacaoRodada.FALHOU, Decimal("0"))
    assert conta_no_limite(SituacaoRodada.FALHOU, Decimal("0.01"))
    assert conta_no_limite(SituacaoRodada.PARCIAL, Decimal("0"))
    assert conta_no_limite(SituacaoRodada.CONCLUIDA, Decimal("0.27"))
    assert conta_no_limite(SituacaoRodada.NA_FILA, Decimal("0"))
    assert conta_no_limite(SituacaoRodada.RODANDO, Decimal("0"))


def test_inicio_do_dia_e_o_de_brasilia() -> None:
    # 01:00 UTC de 15/12 ainda e 22:00 de 14/12 em Brasilia (UTC-3)
    inicio = inicio_do_dia(datetime(2026, 12, 15, 1, 0, tzinfo=UTC))
    assert inicio == datetime(2026, 12, 14, 3, 0, tzinfo=UTC)
    # 04:00 UTC de 15/12 ja e 01:00 de 15/12 em Brasilia
    inicio = inicio_do_dia(datetime(2026, 12, 15, 4, 0, tzinfo=UTC))
    assert inicio == datetime(2026, 12, 15, 3, 0, tzinfo=UTC)


def test_golden_pronto_89_e_meio_por_cento_nao_arredonda_para_90() -> None:
    """O portao exige 90% de verdade: 179/200 (89,5%) mostra 0,90 com 2 casas, mas nao passa."""
    itens, decisoes = _cenario(200)
    p = golden_pronto(itens, decisoes, _marcas_de_todos(200, discordos=21))
    assert not p.pronto
    assert [f.tipo for f in p.faltas] == ["concordancia_baixa"]
