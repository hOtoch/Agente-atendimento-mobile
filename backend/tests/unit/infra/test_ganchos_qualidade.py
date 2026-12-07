"""Rotina diaria da qualidade: dia de ontem em Brasilia (qualquer que seja o relogio do servidor),
depois limpa o que passou da retencao. Sem banco e sem LLM."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

import pytest

from app.application.qualidade.analisar import AnalisarDia
from app.domain.qualidade.modelos import Limites
from app.infra import composicao
from app.infra.ganchos import qualidade
from app.infra.settings import Settings


@pytest.mark.parametrize(
    ("agora", "esperado"),
    [
        # cron das 07h UTC (04h em Brasilia): ontem e o dia 06
        (datetime(2026, 12, 7, 7, 0, tzinfo=UTC), date(2026, 12, 6)),
        # servidor ainda "no dia 7" em UTC mas 23h30 do dia 6 em Brasilia: ontem e o dia 5
        (datetime(2026, 12, 7, 2, 30, tzinfo=UTC), date(2026, 12, 5)),
        # 00h10 do dia 7 em Brasilia (03h10 UTC)
        (datetime(2026, 12, 7, 3, 10, tzinfo=UTC), date(2026, 12, 6)),
        # servidor em outro fuso: o instante e o mesmo
        (datetime(2026, 12, 7, 4, 0, tzinfo=timezone(timedelta(hours=-3))), date(2026, 12, 6)),
        (datetime(2026, 12, 7, 16, 0, tzinfo=timezone(timedelta(hours=9))), date(2026, 12, 6)),
        (datetime(2026, 1, 1, 5, 0, tzinfo=UTC), date(2025, 12, 31)),
    ],
)
def test_ontem_em_brasilia_independe_do_relogio_do_servidor(
    agora: datetime, esperado: date
) -> None:
    assert qualidade.ontem_em_brasilia(agora) == esperado


class GravacaoFalsa:
    def __init__(self) -> None:
        self.limpezas: list[date] = []

    async def apagar_anteriores_a(self, dia: date) -> int:
        self.limpezas.append(dia)
        return 4


async def test_rotina_analisa_ontem_e_limpa_alem_da_retencao() -> None:
    analisados: list[date] = []

    async def analisar(dia: date) -> int:
        analisados.append(dia)
        return 7

    gravacao = GravacaoFalsa()
    rotina = qualidade.criar_rotina(
        analisar,
        gravacao,
        dias=90,
        agora=lambda: datetime(2026, 12, 7, 7, 0, tzinfo=UTC),
    )

    assert await rotina() == 7

    assert analisados == [date(2026, 12, 6)]
    assert gravacao.limpezas == [date(2026, 12, 7) - timedelta(days=90)]


async def test_rotina_limpa_mesmo_quando_a_analise_falha() -> None:
    async def analisar(dia: date) -> int:
        raise RuntimeError("banco fora")

    gravacao = GravacaoFalsa()
    rotina = qualidade.criar_rotina(
        analisar, gravacao, dias=90, agora=lambda: datetime(2026, 12, 7, 7, 0, tzinfo=UTC)
    )

    with pytest.raises(RuntimeError):
        await rotina()
    assert len(gravacao.limpezas) == 1


def test_limites_vem_do_settings() -> None:
    padrao = composicao.limites_de_qualidade(Settings())
    assert padrao == Limites(
        respostas_ate_o_preco=2,
        ferramentas_por_turno=4,
        repeticoes_loop=2,
        fator_custo=2,
        amostra_minima_custo=20,
    )
    ajustado = composicao.limites_de_qualidade(
        Settings(
            qualidade_respostas_ate_o_preco=3,
            qualidade_ferramentas_por_turno=6,
            qualidade_repeticoes_loop=3,
            qualidade_fator_custo=3,
            qualidade_amostra_minima_custo=50,
        )
    )
    assert ajustado == Limites(3, 6, 3, 3, 50)
    assert Settings().qualidade_dias == 90


def test_composicao_monta_o_caso_de_uso(monkeypatch: pytest.MonkeyPatch) -> None:
    factory: Any = object()
    caso = composicao.criar_analise_de_qualidade(factory, Settings())
    assert isinstance(caso, AnalisarDia)
