"""Retencao dos backups (spec 027): 7 diarios + 4 semanais + 6 mensais, sem repetir cópia."""

from __future__ import annotations

import importlib.util
import sys
from datetime import date, timedelta
from types import ModuleType

from tests.unit.scripts.carregar import BACKEND


def _carregar() -> ModuleType:
    if "backup_retencao" in sys.modules:
        return sys.modules["backup_retencao"]
    spec = importlib.util.spec_from_file_location(
        "backup_retencao", BACKEND / "scripts" / "backup_retencao.py"
    )
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["backup_retencao"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


selecionar_para_apagar = _carregar().selecionar_para_apagar
mais_antigas_que = _carregar().mais_antigas_que


def _dias(fim: date, quantos: int) -> list[date]:
    """`quantos` dias seguidos terminando em `fim` (inclusive)."""
    return [fim - timedelta(days=i) for i in range(quantos)]


def _mantidas(datas: list[date], hoje: date, **kw: int) -> set[date]:
    return set(datas) - selecionar_para_apagar(datas, hoje, **kw)


def test_lista_vazia_nao_apaga_nada() -> None:
    assert selecionar_para_apagar([], date(2026, 12, 11)) == set()


def test_uma_copia_so_nunca_e_apagada() -> None:
    hoje = date(2026, 12, 11)
    assert selecionar_para_apagar([date(2020, 1, 1)], hoje) == set()


def test_ate_sete_dias_seguidos_nada_sai() -> None:
    hoje = date(2026, 12, 11)
    assert selecionar_para_apagar(_dias(hoje, 7), hoje) == set()


def test_200_dias_seguidos_sobram_17_sem_repetir() -> None:
    hoje = date(2026, 12, 11)
    datas = _dias(hoje, 200)
    mantidas = _mantidas(datas, hoje)
    assert len(mantidas) == 17


def test_400_dias_seguidos_tambem_sobram_17() -> None:
    hoje = date(2026, 12, 11)
    assert len(_mantidas(_dias(hoje, 400), hoje)) == 17


def test_200_dias_seguidos_17_em_qualquer_dia_da_semana_e_do_mes() -> None:
    for desvio in range(0, 60):
        hoje = date(2026, 12, 11) - timedelta(days=desvio)
        assert len(_mantidas(_dias(hoje, 200), hoje)) == 17, hoje


def test_exemplo_com_datas_reais() -> None:
    # sexta 2026-12-11: diarios 05..11/12; janela semanal 07/11..04/12; mensal 06/11 para tras
    hoje = date(2026, 12, 11)
    mantidas = _mantidas(_dias(hoje, 200), hoje)
    diarios = {date(2026, 12, d) for d in range(5, 12)}
    assert diarios <= mantidas
    # semana ISO de 30/11 a 06/12: 05 e 06/12 sao diarios, entao a mais recente restante e 04/12
    assert date(2026, 12, 4) in mantidas
    # semanas anteriores: domingos 29/11, 22/11 e 15/11
    assert {date(2026, 11, 29), date(2026, 11, 22), date(2026, 11, 15)} <= mantidas
    # mensais: ultimo dia disponivel de cada mes anterior ao corte semanal
    assert date(2026, 10, 31) in mantidas
    assert date(2026, 9, 30) in mantidas


def test_nunca_apaga_a_mais_recente() -> None:
    hoje = date(2026, 12, 11)
    datas = [date(2026, 3, 1), date(2026, 3, 2), date(2026, 4, 1)]
    apagar = selecionar_para_apagar(datas, hoje)
    assert date(2026, 4, 1) not in apagar
    assert len(apagar) < len(datas)


def test_copias_velhas_demais_sobra_so_a_mais_recente_do_mes_dentro_da_janela() -> None:
    hoje = date(2026, 12, 11)
    antigas = _dias(date(2024, 5, 31), 40)  # tudo de 2024: fora da janela mensal
    apagar = selecionar_para_apagar(antigas, hoje)
    # a mais recente de todas nunca sai
    assert date(2024, 5, 31) not in apagar
    assert len(apagar) == 39


def test_semana_iso_na_virada_de_ano() -> None:
    # 2027-01-01 (sexta) pertence a semana ISO 53 de 2026: 28/12 a 03/01 e uma semana so;
    # 04/01 ja e a semana 1.
    hoje = date(2027, 1, 20)
    datas = [
        date(2026, 12, 28),
        date(2026, 12, 30),
        date(2027, 1, 1),
        date(2027, 1, 3),
        date(2027, 1, 4),
    ]
    apagar = selecionar_para_apagar(datas, hoje, diarios=0, semanais=4, mensais=0)
    assert apagar == {date(2026, 12, 28), date(2026, 12, 30), date(2027, 1, 1)}


def test_buracos_nao_quebram_a_regra() -> None:
    hoje = date(2026, 12, 11)
    datas = [
        date(2026, 12, 11),
        date(2026, 12, 3),
        date(2026, 11, 20),
        date(2026, 11, 2),
        date(2026, 8, 15),
        date(2026, 2, 1),
    ]
    # diario, semana, semana, mes (nov), mes (ago); fev/2026 esta alem dos 6 meses mensais e sai
    assert selecionar_para_apagar(datas, hoje) == {date(2026, 2, 1)}


def test_datas_futuras_nunca_sao_apagadas() -> None:
    hoje = date(2026, 12, 11)
    futuras = {hoje + timedelta(days=n) for n in (1, 2, 30)}
    datas = _dias(hoje, 200) + sorted(futuras)
    apagar = selecionar_para_apagar(datas, hoje)
    assert not (apagar & futuras)
    assert len(set(datas) - apagar - futuras) == 17


def test_datas_repetidas_na_entrada() -> None:
    hoje = date(2026, 12, 11)
    datas = _dias(hoje, 30) + _dias(hoje, 30)
    assert len(_mantidas(datas, hoje)) == len(_mantidas(_dias(hoje, 30), hoje))


def test_parametros_diarios_semanais_mensais() -> None:
    hoje = date(2026, 12, 11)
    mantidas = _mantidas(_dias(hoje, 400), hoje, diarios=3, semanais=2, mensais=1)
    assert len(mantidas) == 6


def test_so_diarios() -> None:
    hoje = date(2026, 12, 11)
    mantidas = _mantidas(_dias(hoje, 50), hoje, diarios=7, semanais=0, mensais=0)
    assert mantidas == set(_dias(hoje, 7))


# --- mais_antigas_que (midias-removidas) ------------------------------------------------


def test_mais_antigas_que_seis_meses() -> None:
    hoje = date(2026, 12, 11)
    datas = [date(2026, 6, 10), date(2026, 6, 11), date(2026, 6, 12), date(2026, 12, 10)]
    # corte = 2026-06-11: so o que e estritamente anterior sai
    assert mais_antigas_que(datas, hoje) == {date(2026, 6, 10)}


def test_mais_antigas_que_corte_com_fim_de_mes() -> None:
    hoje = date(2026, 8, 31)  # 6 meses antes: 28/02/2026 (fevereiro nao tem 31)
    datas = [date(2026, 2, 27), date(2026, 2, 28), date(2026, 3, 1)]
    assert mais_antigas_que(datas, hoje) == {date(2026, 2, 27)}


def test_mais_antigas_que_virada_de_ano_e_futuro() -> None:
    hoje = date(2027, 1, 5)
    datas = [date(2026, 7, 4), date(2026, 7, 5), date(2027, 1, 6)]
    assert mais_antigas_que(datas, hoje) == {date(2026, 7, 4)}
    assert mais_antigas_que([], hoje) == set()
    assert mais_antigas_que(datas, hoje, meses=1) == {date(2026, 7, 4), date(2026, 7, 5)}
