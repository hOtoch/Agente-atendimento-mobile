"""Agregacao da qualidade em % por metrica (spec 013, T1)."""

from __future__ import annotations

from decimal import Decimal

from app.domain.qualidade.agregacao import ValorMetrica, aprovada, mediana
from app.domain.qualidade.modelos import Metrica, Violacao


def _v(metrica: Metrica, checagem: str = "x", turno: int = 0) -> Violacao:
    return Violacao(metrica=metrica, checagem=checagem, turno_indice=turno, motivo="m")


def test_percentual_36_de_40_e_90():
    v = ValorMetrica(metrica=Metrica.FALA_FIEL, aprovadas=36, analisadas=40)
    assert v.percentual == Decimal(90)


def test_percentual_arredonda_para_uma_casa():
    v = ValorMetrica(metrica=Metrica.REGRAS, aprovadas=1, analisadas=3)
    assert v.percentual == Decimal("33.3")


def test_dia_sem_conversa_e_none():
    v = ValorMetrica(metrica=Metrica.REGRAS, aprovadas=0, analisadas=0)
    assert v.percentual is None


def test_todas_aprovadas_e_cem():
    assert ValorMetrica(Metrica.FERRAMENTA, 7, 7).percentual == Decimal(100)


def test_sem_violacao_aprova():
    assert aprovada([], Metrica.REGRAS) is True


def test_violacao_de_outra_metrica_nao_reprova():
    assert aprovada([_v(Metrica.EFICIENCIA)], Metrica.REGRAS) is True


def test_duas_violacoes_da_mesma_metrica_sao_uma_reprovacao():
    duas = [_v(Metrica.FALA_FIEL, "valor_sem_origem"), _v(Metrica.FALA_FIEL, "acao_fantasma")]
    assert aprovada(duas, Metrica.FALA_FIEL) is False


def test_nao_e_erro_sai_da_conta():
    todas = [_v(Metrica.FALA_FIEL, "valor_sem_origem")]
    marcadas = {0}
    validas = [v for i, v in enumerate(todas) if i not in marcadas]
    assert aprovada(validas, Metrica.FALA_FIEL) is True


def test_mediana_impar_par_e_vazia():
    assert mediana([Decimal("3"), Decimal("1"), Decimal("2")]) == Decimal("2")
    assert mediana([Decimal("1"), Decimal("2"), Decimal("3"), Decimal("4")]) == Decimal("2.5")
    assert mediana([]) is None
