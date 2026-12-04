"""Estilo do turno: o tom do cliente combinado com o perfil da loja (tabela de verdade)."""

from __future__ import annotations

import itertools

import pytest

from app.domain.estilo import (
    FRASE_EMOJI,
    FRASE_TOM,
    TOM_DA_LOJA,
    EstiloLoja,
    EstiloTurno,
    FonteEstilo,
    PoliticaEmoji,
    estilo_do_turno,
    linha_de_estilo,
)
from app.domain.perfil_atendimento import TomPartida, UsoEmoji
from app.domain.registro import Registro, VocativoDaResposta, linha_de_registro

F, N, INF, G = Registro.FORMAL, Registro.NEUTRO, Registro.INFORMAL, Registro.GIRIA
CLIENTE, LOJA = FonteEstilo.CLIENTE, FonteEstilo.LOJA
NUNCA, UM, LIVRE = PoliticaEmoji.NUNCA, PoliticaEmoji.UM, PoliticaEmoji.LIVRE


def _loja(
    tom: TomPartida = TomPartida.NEUTRO,
    emoji: UsoEmoji = UsoEmoji.POUCOS,
    rapport: bool = True,
) -> EstiloLoja:
    return EstiloLoja(tom=tom, emoji=emoji, rapport=rapport)


def test_tom_da_loja_mapeia_os_tres_tons() -> None:
    assert TOM_DA_LOJA == {
        TomPartida.FORMAL: F,
        TomPartida.NEUTRO: N,
        TomPartida.DESCONTRAIDO: INF,
    }


def test_frases_fixas_cobrem_todos_os_valores() -> None:
    assert set(FRASE_TOM) == set(TomPartida)
    assert set(FRASE_EMOJI) == set(UsoEmoji)


# --- sem perfil: igual a hoje ------------------------------------------------------------------


def test_sem_perfil_e_sem_tom_nao_ha_estilo() -> None:
    assert estilo_do_turno(None, True, None) is None
    assert estilo_do_turno(None, False, None) is None


@pytest.mark.parametrize("registro", list(Registro))
@pytest.mark.parametrize("usa", [True, False])
def test_sem_perfil_segue_o_cliente(registro: Registro, usa: bool) -> None:
    estilo = estilo_do_turno(registro, usa, None)
    esperado = UM if usa and registro is not F else NUNCA
    assert estilo == EstiloTurno(tom=registro, emoji=esperado, fonte=CLIENTE, espelha_vocativo=True)


@pytest.mark.parametrize(
    ("registro", "usa", "tratamento", "vocativo"),
    list(
        itertools.product(
            list(Registro),
            [True, False],
            [None, "senhor", "dona Ana"],
            [None, VocativoDaResposta(palavra=None), VocativoDaResposta(palavra="mano")],
        )
    ),
)
def test_sem_perfil_a_linha_e_a_de_registro(
    registro: Registro,
    usa: bool,
    tratamento: str | None,
    vocativo: VocativoDaResposta | None,
) -> None:
    estilo = estilo_do_turno(registro, usa, None)
    assert estilo is not None
    esperado = linha_de_registro(registro, tratamento=tratamento, usa_emoji=usa, vocativo=vocativo)
    assert linha_de_estilo(estilo, loja=None, tratamento=tratamento, vocativo=vocativo) == esperado


# --- com perfil e rapport ligado ---------------------------------------------------------------


@pytest.mark.parametrize("cliente", [None, N])
@pytest.mark.parametrize("usa", [True, False])
@pytest.mark.parametrize(
    ("tom", "emoji", "tom_esperado", "emoji_esperado"),
    [
        (TomPartida.FORMAL, UsoEmoji.NENHUM, F, NUNCA),
        (TomPartida.NEUTRO, UsoEmoji.POUCOS, N, UM),
        (TomPartida.DESCONTRAIDO, UsoEmoji.POUCOS, INF, UM),
        (TomPartida.DESCONTRAIDO, UsoEmoji.BASTANTE, INF, LIVRE),
        (TomPartida.NEUTRO, UsoEmoji.BASTANTE, N, LIVRE),
    ],
)
def test_rapport_e_cliente_neutro_vale_a_loja(
    cliente: Registro | None,
    usa: bool,
    tom: TomPartida,
    emoji: UsoEmoji,
    tom_esperado: Registro,
    emoji_esperado: PoliticaEmoji,
) -> None:
    estilo = estilo_do_turno(cliente, usa, _loja(tom, emoji))
    assert estilo == EstiloTurno(
        tom=tom_esperado, emoji=emoji_esperado, fonte=LOJA, espelha_vocativo=True
    )


@pytest.mark.parametrize("cliente", [F, INF, G])
@pytest.mark.parametrize("usa", [True, False])
@pytest.mark.parametrize("emoji_loja", list(UsoEmoji))
@pytest.mark.parametrize("tom_loja", list(TomPartida))
def test_rapport_e_cliente_marcado_vale_o_cliente(
    cliente: Registro, usa: bool, emoji_loja: UsoEmoji, tom_loja: TomPartida
) -> None:
    estilo = estilo_do_turno(cliente, usa, _loja(tom_loja, emoji_loja))
    libera = usa and cliente is not F and emoji_loja is not UsoEmoji.NENHUM
    assert estilo == EstiloTurno(
        tom=cliente, emoji=UM if libera else NUNCA, fonte=CLIENTE, espelha_vocativo=True
    )


def test_rapport_loja_formal_cliente_giria_com_emoji() -> None:
    estilo = estilo_do_turno(G, True, _loja(TomPartida.FORMAL, UsoEmoji.POUCOS))
    assert estilo == EstiloTurno(tom=G, emoji=UM, fonte=CLIENTE, espelha_vocativo=True)
    nenhum = estilo_do_turno(G, True, _loja(TomPartida.FORMAL, UsoEmoji.NENHUM))
    assert nenhum is not None
    assert nenhum.emoji is NUNCA


# --- com perfil e rapport desligado ------------------------------------------------------------


@pytest.mark.parametrize("cliente", [None, F, N, INF, G])
@pytest.mark.parametrize("usa", [True, False])
@pytest.mark.parametrize("emoji_loja", list(UsoEmoji))
@pytest.mark.parametrize("tom_loja", list(TomPartida))
def test_sem_rapport_vale_sempre_a_loja_e_sem_vocativo(
    cliente: Registro | None, usa: bool, emoji_loja: UsoEmoji, tom_loja: TomPartida
) -> None:
    estilo = estilo_do_turno(cliente, usa, _loja(tom_loja, emoji_loja, rapport=False))
    politica = {UsoEmoji.NENHUM: NUNCA, UsoEmoji.POUCOS: UM, UsoEmoji.BASTANTE: LIVRE}
    assert estilo == EstiloTurno(
        tom=TOM_DA_LOJA[tom_loja], emoji=politica[emoji_loja], fonte=LOJA, espelha_vocativo=False
    )


# --- a linha -----------------------------------------------------------------------------------


def test_linha_da_loja_traz_tom_e_emoji_da_loja() -> None:
    loja = _loja(TomPartida.DESCONTRAIDO, UsoEmoji.POUCOS)
    estilo = estilo_do_turno(N, False, loja)
    assert estilo is not None
    linha = linha_de_estilo(estilo, loja=loja, tratamento=None, vocativo=None)
    assert linha.startswith("Estilo desta resposta (o da loja): ")
    assert FRASE_TOM[TomPartida.DESCONTRAIDO] in linha
    assert "um emoji" in linha
    assert "Trate o cliente" not in linha


@pytest.mark.parametrize(
    ("emoji", "trecho"),
    [
        (UsoEmoji.NENHUM, "Não use emoji."),
        (UsoEmoji.POUCOS, "no máximo um emoji"),
        (UsoEmoji.BASTANTE, "com frequência"),
    ],
)
def test_linha_da_loja_frase_de_emoji_por_politica(emoji: UsoEmoji, trecho: str) -> None:
    loja = _loja(TomPartida.NEUTRO, emoji, rapport=False)
    estilo = estilo_do_turno(None, True, loja)
    assert estilo is not None
    assert trecho in linha_de_estilo(estilo, loja=loja, tratamento=None, vocativo=None)


def test_sem_rapport_cliente_formal_com_tratamento_e_sem_apelido() -> None:
    loja = _loja(TomPartida.DESCONTRAIDO, UsoEmoji.POUCOS, rapport=False)
    estilo = estilo_do_turno(F, False, loja)
    assert estilo is not None
    voc = VocativoDaResposta(palavra="mano")
    linha = linha_de_estilo(estilo, loja=loja, tratamento="senhor", vocativo=voc)
    assert linha.startswith("Estilo desta resposta (o da loja): ")
    assert "Trate o cliente por 'senhor' em todas as respostas." in linha
    assert "mano" not in linha
    assert "apelido" not in linha


def test_sem_rapport_nunca_cita_apelido_sem_tratamento() -> None:
    loja = _loja(rapport=False)
    estilo = estilo_do_turno(G, True, loja)
    assert estilo is not None
    linha = linha_de_estilo(
        estilo, loja=loja, tratamento=None, vocativo=VocativoDaResposta(palavra="mano")
    )
    assert "mano" not in linha
    assert "apelido" not in linha


def test_com_rapport_e_cliente_neutro_a_linha_da_loja_pode_trazer_o_vocativo() -> None:
    loja = _loja()
    estilo = estilo_do_turno(N, False, loja)
    assert estilo is not None
    linha = linha_de_estilo(
        estilo, loja=loja, tratamento=None, vocativo=VocativoDaResposta(palavra="chefe")
    )
    assert "'chefe'" in linha


def test_cliente_com_perfil_igual_a_registro_quando_a_loja_permite_emoji() -> None:
    loja = _loja(TomPartida.FORMAL, UsoEmoji.POUCOS)
    estilo = estilo_do_turno(G, True, loja)
    assert estilo is not None
    voc = VocativoDaResposta(palavra="mano")
    assert linha_de_estilo(estilo, loja=loja, tratamento=None, vocativo=voc) == linha_de_registro(
        G, tratamento=None, usa_emoji=True, vocativo=voc
    )


def test_cliente_com_perfil_que_proibe_emoji_diz_nao_use() -> None:
    loja = _loja(TomPartida.FORMAL, UsoEmoji.NENHUM)
    estilo = estilo_do_turno(G, True, loja)
    assert estilo is not None
    linha = linha_de_estilo(estilo, loja=loja, tratamento=None, vocativo=None)
    assert linha == linha_de_registro(G, tratamento=None, usa_emoji=False, vocativo=None)
    assert linha.endswith("Não use emoji.")


def test_rapport_loja_bastante_cliente_neutro_emoji_livre() -> None:
    loja = _loja(TomPartida.NEUTRO, UsoEmoji.BASTANTE)
    estilo = estilo_do_turno(N, False, loja)
    assert estilo is not None
    assert estilo.emoji is LIVRE
    assert "com frequência" in linha_de_estilo(estilo, loja=loja, tratamento=None, vocativo=None)
