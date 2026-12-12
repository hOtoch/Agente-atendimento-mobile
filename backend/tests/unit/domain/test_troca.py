"""Avaliação de troca do usado (context.md §3.1)."""

from dataclasses import replace

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.domain.ficha import UsadoInformado
from app.domain.troca import (
    SEM,
    AvaliacaoNaLoja,
    CondicaoParcial,
    CondicaoUsado,
    EstimativaTroca,
    LinhaTroca,
    MotivoLoja,
    TabelaTroca,
    ValorTroca,
    avaliacao_fechada,
    avaliar_troca,
    estimar_troca,
    limitar_troca,
    maximo_sem_avarias,
    motivo_fora_da_tabela,
)
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

IPHONE_16 = ModeloAparelho.de("iPhone 16")
IPHONE_15 = ModeloAparelho.de("iPhone 15")
GALAXY = ModeloAparelho.de("S24", marca="Samsung")
R = Dinheiro.de


def linha(
    modelo: ModeloAparelho = IPHONE_16,
    capacidade: int = 128,
    sem_detalhes: str = "3100",
    **descontos: Dinheiro | object,
) -> LinhaTroca:
    base: dict[str, Dinheiro | object] = {
        "desconto_tela": R("600"),
        "desconto_traseira": SEM,
        "desconto_carcaca": R("300"),
        "desconto_bateria": R("190"),
    }
    base.update(descontos)
    return LinhaTroca(
        modelo=modelo,
        capacidade=Capacidade(capacidade),
        valor_sem_detalhes=R(sem_detalhes),
        limite_bateria_pct=80,
        **base,  # type: ignore[arg-type]
    )


def tabela(*linhas: LinhaTroca, outras: tuple[LinhaTroca, ...] = ()) -> TabelaTroca:
    return TabelaTroca(linhas_apple=tuple(linhas), linhas_outras_marcas=outras)


def usado(**kw: object) -> CondicaoUsado:
    base: dict[str, object] = {
        "tela_danificada": False,
        "traseira_danificada": False,
        "carcaca_marcada": False,
        "bateria_pct": 100,
        "camera_ok": True,
        "outros_defeitos": (),
        "peca_trocada": False,
    }
    base.update(kw)
    return CondicaoUsado(**base)  # type: ignore[arg-type]


def avaliar(
    tab: TabelaTroca, cond: CondicaoUsado, modelo: ModeloAparelho = IPHONE_16, cap: int = 128
) -> ValorTroca | AvaliacaoNaLoja:
    return avaliar_troca(tab, modelo, Capacidade(cap), cond)


def motivo(res: ValorTroca | AvaliacaoNaLoja) -> MotivoLoja:
    assert isinstance(res, AvaliacaoNaLoja)
    return res.motivo


def test_exemplo_oficial() -> None:
    res = avaliar(tabela(linha()), usado(tela_danificada=True, bateria_pct=79))
    assert isinstance(res, ValorTroca)
    assert res.valor == R("2310")
    assert dict(res.descontos_aplicados) == {"tela": R("600"), "bateria": R("190")}


def test_aparelho_perfeito_vale_o_valor_sem_detalhes() -> None:
    res = avaliar(tabela(linha()), usado())
    assert res == ValorTroca(valor=R("3100"), descontos_aplicados=())


def test_bateria_exatamente_no_limite_nao_desconta() -> None:
    res = avaliar(tabela(linha()), usado(bateria_pct=80))
    assert isinstance(res, ValorTroca)
    assert res.valor == R("3100")
    assert res.descontos_aplicados == ()


def test_bateria_um_ponto_abaixo_do_limite_desconta() -> None:
    res = avaliar(tabela(linha()), usado(bateria_pct=79))
    assert isinstance(res, ValorTroca)
    assert res.valor == R("2910")


def test_sem_em_problema_relatado_manda_para_loja() -> None:
    res = avaliar(tabela(linha()), usado(traseira_danificada=True))
    assert motivo(res) is MotivoLoja.SEM_VALOR_WHATSAPP


def test_sem_em_problema_nao_relatado_e_ignorado() -> None:
    res = avaliar(tabela(linha()), usado(carcaca_marcada=True))
    assert isinstance(res, ValorTroca)
    assert res.valor == R("2800")


def test_sem_na_bateria_so_vale_se_abaixo_do_limite() -> None:
    tab = tabela(linha(desconto_bateria=SEM))
    assert isinstance(avaliar(tab, usado(bateria_pct=80)), ValorTroca)
    assert motivo(avaliar(tab, usado(bateria_pct=79))) is MotivoLoja.SEM_VALOR_WHATSAPP


def test_desconto_zero_nao_desconta_nem_aparece() -> None:
    tab = tabela(linha(desconto_tela=R("0")))
    res = avaliar(tab, usado(tela_danificada=True))
    assert isinstance(res, ValorTroca)
    assert res.valor == R("3100")
    assert res.descontos_aplicados == ()


def test_descontos_acumulados() -> None:
    res = avaliar(
        tabela(linha()), usado(tela_danificada=True, carcaca_marcada=True, bateria_pct=70)
    )
    assert isinstance(res, ValorTroca)
    assert res.valor == R("2010")
    assert [m for m, _ in res.descontos_aplicados] == ["tela", "carcaca", "bateria"]


def test_camera_com_defeito_manda_para_loja() -> None:
    assert motivo(avaliar(tabela(linha()), usado(camera_ok=False))) is MotivoLoja.OUTRO_DEFEITO


def test_outros_defeitos_mandam_para_loja() -> None:
    res = avaliar(tabela(linha()), usado(outros_defeitos=("Face ID",)))
    assert motivo(res) is MotivoLoja.OUTRO_DEFEITO


def test_peca_trocada_manda_para_loja() -> None:
    assert motivo(avaliar(tabela(linha()), usado(peca_trocada=True))) is MotivoLoja.PECA_TROCADA


def test_capacidade_inexistente_usa_menor_proxima() -> None:
    tab = tabela(
        linha(capacidade=128, sem_detalhes="3100"), linha(capacidade=512, sem_detalhes="4000")
    )
    res = avaliar(tab, usado(), cap=256)
    assert isinstance(res, ValorTroca)
    assert res.valor == R("3100")


def test_capacidade_acima_de_todas_usa_a_maior() -> None:
    tab = tabela(linha(capacidade=128), linha(capacidade=256, sem_detalhes="3500"))
    res = avaliar(tab, usado(), cap=1024)
    assert isinstance(res, ValorTroca)
    assert res.valor == R("3500")


def test_capacidade_exata_tem_prioridade() -> None:
    tab = tabela(linha(capacidade=128), linha(capacidade=256, sem_detalhes="3500"))
    res = avaliar(tab, usado(), cap=256)
    assert isinstance(res, ValorTroca)
    assert res.valor == R("3500")


def test_capacidade_abaixo_da_tabela_manda_para_loja() -> None:
    res = avaliar(tabela(linha(capacidade=128)), usado(), cap=64)
    assert motivo(res) is MotivoLoja.CAPACIDADE_ABAIXO_DA_TABELA


def test_buscar_devolve_none_para_modelo_ausente_e_linha_para_presente() -> None:
    tab = tabela(linha(capacidade=128), linha(capacidade=256))
    assert tab.buscar(IPHONE_15, Capacidade(128)) is None
    achada = tab.buscar(IPHONE_16, Capacidade(200))
    assert achada is not None
    assert achada.capacidade == 128


def test_valor_zero_manda_para_loja() -> None:
    tab = tabela(linha(sem_detalhes="600"))
    res = avaliar(tab, usado(tela_danificada=True))
    assert motivo(res) is MotivoLoja.VALOR_NAO_POSITIVO


def test_valor_negativo_manda_para_loja() -> None:
    tab = tabela(linha(sem_detalhes="500"))
    res = avaliar(tab, usado(tela_danificada=True))
    assert motivo(res) is MotivoLoja.VALOR_NAO_POSITIVO


def test_modelo_apple_fora_da_tabela() -> None:
    res = avaliar(tabela(linha()), usado(), modelo=IPHONE_15)
    assert motivo(res) is MotivoLoja.MODELO_FORA_DA_TABELA


def test_modelo_apple_desconhecido_fora_da_tabela() -> None:
    res = avaliar(tabela(linha()), usado(), modelo=ModeloAparelho.de("iPhone 99"))
    assert motivo(res) is MotivoLoja.MODELO_FORA_DA_TABELA


def test_outra_marca_sem_tabela_manda_para_loja() -> None:
    res = avaliar(tabela(linha()), usado(), modelo=GALAXY)
    assert motivo(res) is MotivoLoja.OUTRA_MARCA


def test_outra_marca_com_linha_avalia_normalmente() -> None:
    tab = tabela(linha(), outras=(linha(modelo=GALAXY, capacidade=256, sem_detalhes="2000"),))
    res = avaliar(tab, usado(tela_danificada=True), modelo=GALAXY, cap=256)
    assert isinstance(res, ValorTroca)
    assert res.valor == R("1400")


def test_outra_marca_com_tabela_mas_modelo_ausente_e_outra_marca() -> None:
    outro = ModeloAparelho.de("Edge", marca="Motorola")
    tab = tabela(linha(), outras=(linha(modelo=GALAXY),))
    assert motivo(avaliar(tab, usado(), modelo=outro)) is MotivoLoja.OUTRA_MARCA


# --- precedência: peça trocada > outro defeito > marca/modelo > capacidade > SEM > valor ---


def test_precedencia_peca_trocada_antes_de_outro_defeito() -> None:
    res = avaliar(tabela(linha()), usado(peca_trocada=True, camera_ok=False))
    assert motivo(res) is MotivoLoja.PECA_TROCADA


def test_precedencia_defeito_antes_de_modelo_fora_da_tabela() -> None:
    res = avaliar(tabela(linha()), usado(camera_ok=False), modelo=IPHONE_15)
    assert motivo(res) is MotivoLoja.OUTRO_DEFEITO


def test_precedencia_outra_marca_antes_de_capacidade() -> None:
    res = avaliar(tabela(linha()), usado(), modelo=GALAXY, cap=64)
    assert motivo(res) is MotivoLoja.OUTRA_MARCA


def test_precedencia_capacidade_antes_de_sem() -> None:
    res = avaliar(tabela(linha()), usado(traseira_danificada=True), cap=64)
    assert motivo(res) is MotivoLoja.CAPACIDADE_ABAIXO_DA_TABELA


def test_precedencia_sem_antes_de_valor_nao_positivo() -> None:
    tab = tabela(linha(sem_detalhes="100"))
    res = avaliar(tab, usado(tela_danificada=True, traseira_danificada=True))
    assert motivo(res) is MotivoLoja.SEM_VALOR_WHATSAPP


def test_condicao_valida_bateria() -> None:
    with pytest.raises(ValueError):
        usado(bateria_pct=101)
    with pytest.raises(ValueError):
        usado(bateria_pct=-1)


def test_linha_e_imutavel() -> None:
    with pytest.raises(AttributeError):
        linha().valor_sem_detalhes = R("1")  # type: ignore[misc]
    assert replace(linha(), limite_bateria_pct=90).limite_bateria_pct == 90


def test_condicao_sem_camera_defeitos_e_peca_assume_aparelho_sem_esses_problemas() -> None:
    cond = CondicaoUsado(
        tela_danificada=False, traseira_danificada=False, carcaca_marcada=False, bateria_pct=90
    )
    assert (cond.camera_ok, cond.outros_defeitos, cond.peca_trocada) == (True, (), False)


def test_motivo_fora_da_tabela_antes_de_perguntar_o_estado() -> None:
    tab = tabela(linha(capacidade=128), outras=(linha(modelo=GALAXY),))
    assert motivo_fora_da_tabela(tab, IPHONE_16, Capacidade(256)) is None
    assert motivo_fora_da_tabela(tab, IPHONE_16, None) is None
    assert motivo_fora_da_tabela(tab, IPHONE_15, None) is MotivoLoja.MODELO_FORA_DA_TABELA
    assert motivo_fora_da_tabela(tab, IPHONE_16, Capacidade(64)) is (
        MotivoLoja.CAPACIDADE_ABAIXO_DA_TABELA
    )
    pixel = ModeloAparelho.de("Pixel 9", marca="Google")
    assert motivo_fora_da_tabela(tab, pixel, None) is MotivoLoja.OUTRA_MARCA
    assert motivo_fora_da_tabela(tab, GALAXY, Capacidade(128)) is None


# --- estimativa com estado parcial (spec 010) ---


def estimar(
    tab: TabelaTroca, cond: CondicaoParcial, modelo: ModeloAparelho = IPHONE_16, cap: int = 128
) -> EstimativaTroca | AvaliacaoNaLoja:
    return estimar_troca(tab, modelo, Capacidade(cap), cond)


def tabela_13() -> TabelaTroca:
    return tabela(
        linha(
            IPHONE_15,
            128,
            "2000",
            desconto_tela=R("380"),
            desconto_traseira=R("200"),
            desconto_carcaca=R("150"),
            desconto_bateria=R("100"),
        )
    )


def test_estimativa_parcial_desconta_o_contado() -> None:
    res = estimar(tabela_13(), CondicaoParcial(tela_danificada=True), IPHONE_15)
    assert isinstance(res, EstimativaTroca)
    assert res.valor == R("1620")
    assert res.completa is False
    assert dict(res.descontos_aplicados) == {"tela": R("380")}


def test_estimativa_sem_estado_e_valor_sem_detalhes() -> None:
    res = estimar(tabela_13(), CondicaoParcial(), IPHONE_15)
    assert res == EstimativaTroca(valor=R("2000"), completa=False, descontos_aplicados=())


def test_estimativa_bateria_none_nao_desconta_e_informada_baixa_desconta() -> None:
    res = estimar(tabela_13(), CondicaoParcial(tela_danificada=False), IPHONE_15)
    assert isinstance(res, EstimativaTroca)
    assert res.valor == R("2000")
    res = estimar(tabela_13(), CondicaoParcial(bateria_pct=79), IPHONE_15)
    assert isinstance(res, EstimativaTroca)
    assert res.valor == R("1900")


def test_estimativa_completa_marca_completa() -> None:
    cond = CondicaoParcial(
        tela_danificada=False, traseira_danificada=False, carcaca_marcada=False, bateria_pct=90
    )
    assert cond.completa
    res = estimar(tabela_13(), cond, IPHONE_15)
    assert isinstance(res, EstimativaTroca)
    assert res.completa is True
    assert not CondicaoParcial(tela_danificada=False).completa
    assert not CondicaoParcial(
        tela_danificada=False, traseira_danificada=False, carcaca_marcada=False
    ).completa


def test_estimativa_fora_da_tabela() -> None:
    assert motivo(estimar(tabela(linha()), CondicaoParcial(), GALAXY)) is (MotivoLoja.OUTRA_MARCA)
    assert motivo(estimar(tabela(linha()), CondicaoParcial(), IPHONE_15)) is (
        MotivoLoja.MODELO_FORA_DA_TABELA
    )
    assert motivo(estimar(tabela(linha()), CondicaoParcial(), cap=64)) is (
        MotivoLoja.CAPACIDADE_ABAIXO_DA_TABELA
    )


def test_estimativa_defeito_e_peca_trocada_vao_para_a_loja() -> None:
    tab = tabela(linha())
    assert motivo(estimar(tab, CondicaoParcial(peca_trocada=True))) is MotivoLoja.PECA_TROCADA
    assert motivo(estimar(tab, CondicaoParcial(camera_ok=False))) is MotivoLoja.OUTRO_DEFEITO
    assert (
        motivo(estimar(tab, CondicaoParcial(outros_defeitos=("som baixo",))))
        is MotivoLoja.OUTRO_DEFEITO
    )
    assert isinstance(
        estimar(tab, CondicaoParcial(outros_defeitos=(), camera_ok=True)), EstimativaTroca
    )


def test_estimativa_sem_em_problema_informado_vai_para_a_loja() -> None:
    res = estimar(tabela(linha()), CondicaoParcial(traseira_danificada=True))
    assert motivo(res) is MotivoLoja.SEM_VALOR_WHATSAPP


def test_estimativa_valor_nao_positivo() -> None:
    tab = tabela(linha(sem_detalhes="500"))
    assert motivo(estimar(tab, CondicaoParcial(tela_danificada=True))) is (
        MotivoLoja.VALOR_NAO_POSITIVO
    )


TABELA_PROPRIEDADE = tabela(
    linha(IPHONE_16, 128, "3100"),
    linha(IPHONE_16, 256, "3500"),
    outras=(linha(GALAXY, 128, "1500"),),
)
TABELA_PROPRIEDADE_SEM = tabela(
    linha(IPHONE_16, 128, "3100", desconto_tela=SEM),
    linha(IPHONE_16, 256, "3500", desconto_tela=SEM),
    outras=(linha(GALAXY, 128, "1500", desconto_tela=SEM),),
)


@settings(suppress_health_check=[HealthCheck.too_slow], deadline=None)
@given(
    tela=st.booleans(),
    traseira=st.booleans(),
    carcaca=st.booleans(),
    bateria=st.integers(0, 100),
    camera=st.booleans(),
    defeitos=st.lists(st.text(min_size=1, max_size=5), max_size=2).map(tuple),
    trocada=st.booleans(),
    modelo=st.sampled_from([IPHONE_16, IPHONE_15, GALAXY]),
    cap=st.sampled_from([64, 128, 256]),
    sem_valor=st.sampled_from([True, False]),
)
def test_estimativa_completa_igual_avaliar_troca(
    tela: bool,
    traseira: bool,
    carcaca: bool,
    bateria: int,
    camera: bool,
    defeitos: tuple[str, ...],
    trocada: bool,
    modelo: ModeloAparelho,
    cap: int,
    sem_valor: bool,
) -> None:
    tab = TABELA_PROPRIEDADE_SEM if sem_valor else TABELA_PROPRIEDADE
    completa = CondicaoParcial(
        tela_danificada=tela,
        traseira_danificada=traseira,
        carcaca_marcada=carcaca,
        bateria_pct=bateria,
        camera_ok=camera,
        outros_defeitos=defeitos,
        peca_trocada=trocada,
    )
    estado = CondicaoUsado(tela, traseira, carcaca, bateria, camera, defeitos, trocada)
    esperado = avaliar_troca(tab, modelo, Capacidade(cap), estado)
    obtido = estimar_troca(tab, modelo, Capacidade(cap), completa)
    if isinstance(esperado, AvaliacaoNaLoja):
        assert obtido == esperado
    else:
        assert isinstance(obtido, EstimativaTroca)
        assert obtido.valor == esperado.valor
        assert obtido.descontos_aplicados == esperado.descontos_aplicados
        assert obtido.completa is True


# --- avaliacao_fechada / maximo_sem_avarias (spec 015) ---------------------------------------


def _usado_informado(**kw: object) -> UsadoInformado:
    base: dict[str, object] = {
        "modelo": IPHONE_16,
        "capacidade": Capacidade(128),
        "tela_danificada": False,
        "traseira_danificada": False,
        "carcaca_marcada": False,
        "bateria_pct": 92,
    }
    base.update(kw)
    return UsadoInformado(**base)  # type: ignore[arg-type]


def test_avaliacao_fechada_com_as_6_informacoes() -> None:
    assert avaliacao_fechada(_usado_informado()) is True


def test_avaliacao_fechada_com_problemas_informados_tambem_fecha() -> None:
    assert avaliacao_fechada(_usado_informado(tela_danificada=True, bateria_pct=70)) is True


@pytest.mark.parametrize(
    "faltando",
    [
        "modelo",
        "capacidade",
        "tela_danificada",
        "traseira_danificada",
        "carcaca_marcada",
        "bateria_pct",
    ],
)
def test_avaliacao_aberta_se_falta_qualquer_uma(faltando: str) -> None:
    assert avaliacao_fechada(_usado_informado(**{faltando: None})) is False


def test_avaliacao_fechada_nao_exige_camera_nem_outros_defeitos() -> None:
    """Camera, outros defeitos e peca trocada nao sao perguntados."""
    u = _usado_informado(camera_ok=None, outros_defeitos=None, peca_trocada=None)
    assert avaliacao_fechada(u) is True


def test_usado_vazio_nao_esta_fechado() -> None:
    assert avaliacao_fechada(UsadoInformado()) is False


def test_maximo_sem_avarias_e_o_valor_sem_detalhes() -> None:
    assert maximo_sem_avarias(tabela(linha()), IPHONE_16, Capacidade(128)) == R("3100")


def test_maximo_sem_avarias_e_o_mesmo_ate_de_hoje() -> None:
    """Caso real de 2026-12-07: "vale ate R$ 1.050,00 se estiver sem detalhes" (iPhone 11 256GB)."""
    iphone_11 = ModeloAparelho.de("iPhone 11")
    tab = tabela(linha(iphone_11, 256, "1050"))
    ate = estimar_troca(tab, iphone_11, Capacidade(256), CondicaoParcial())
    assert isinstance(ate, EstimativaTroca)
    assert ate.completa is False
    assert maximo_sem_avarias(tab, iphone_11, Capacidade(256)) == ate.valor == R("1050")


def test_maximo_sem_avarias_usa_a_capacidade_mais_proxima_abaixo() -> None:
    tab = tabela(
        linha(capacidade=128, sem_detalhes="3100"), linha(capacidade=256, sem_detalhes="3500")
    )
    assert maximo_sem_avarias(tab, IPHONE_16, Capacidade(512)) == R("3500")
    assert maximo_sem_avarias(tab, IPHONE_16, Capacidade(256)) == R("3500")


def test_maximo_sem_avarias_none_fora_da_tabela() -> None:
    tab = tabela(linha())
    assert maximo_sem_avarias(tab, IPHONE_15, Capacidade(128)) is None  # modelo sem linha
    assert maximo_sem_avarias(tab, GALAXY, Capacidade(128)) is None  # outra marca
    assert maximo_sem_avarias(tab, IPHONE_16, Capacidade(64)) is None  # abaixo da tabela


def test_limitar_troca_nao_passa_do_menor_preco_de_venda() -> None:
    """Rodada 4 (2026-12-09): usado avaliado em R$ 4.100 e o mesmo modelo vendido desde R$ 3.500."""
    assert limitar_troca(R("4100"), [R("3500"), R("3900")]) == R("3500")


def test_limitar_troca_mantem_o_valor_quando_ja_e_menor() -> None:
    assert limitar_troca(R("3000"), [R("3500"), R("3900")]) == R("3000")


def test_limitar_troca_sem_preco_de_venda_fica_com_o_valor_da_tabela() -> None:
    assert limitar_troca(R("4100"), []) == R("4100")
    assert limitar_troca(R("4100"), iter(())) == R("4100")


def test_teto_do_preco_desejado() -> None:
    """Spec 029: tabela R$ 3.000, menor preco do modelo do usado R$ 3.200, desejado R$ 2.500."""
    assert limitar_troca(R("3000"), R("3200"), R("2500")) == R("2500")


def test_teto_do_preco_desejado_acima_dos_outros_nao_muda() -> None:
    assert limitar_troca(R("3000"), R("3200"), R("9000")) == R("3000")


def test_tetos_do_usado_e_do_desejado_juntos() -> None:
    assert limitar_troca(R("4100"), R("3500"), R("3800")) == R("3500")
    assert limitar_troca(R("4100"), R("3500"), R("3300")) == R("3300")


def test_teto_sem_desejado_igual_ao_de_hoje() -> None:
    """Desejado None (e omitido) = sem aquele teto."""
    assert limitar_troca(R("4100"), R("3500"), None) == R("3500")
    assert limitar_troca(R("4100"), R("3500")) == R("3500")
    assert limitar_troca(R("4100"), None, None) == R("4100")
    assert limitar_troca(R("4100"), None) == R("4100")
    assert limitar_troca(R("4100"), None, R("3900")) == R("3900")
