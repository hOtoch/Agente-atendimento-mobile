"""Retencao dos backups no R2 (spec 027): quais copias apagar.

Regra "avo-pai-filho" em tres faixas encadeadas, uma copia nunca ocupa duas vagas:

1. diarios: as copias dos ultimos `diarios` dias;
2. semanais: na janela dos `semanais * 7` dias antes dos diarios, a copia mais recente de cada
   semana ISO (ficam as `semanais` semanas mais recentes);
3. mensais: na janela dos `mensais` meses antes dos semanais, a copia mais recente de cada mes
   (ficam os `mensais` meses mais recentes).

Com copias todos os dias, sobram exatamente `diarios + semanais + mensais` (7 + 4 + 6 = 17).
Pura: sem IO, sem relogio; quem chama passa `hoje` (data de Brasilia).
"""

from __future__ import annotations

import calendar
from collections.abc import Callable, Iterable
from datetime import date, timedelta


def _menos_meses(dia: date, meses: int) -> date:
    """`dia` menos `meses` meses; se o dia nao existir no mes de destino, vai para o ultimo dia."""
    indice = dia.year * 12 + (dia.month - 1) - meses
    ano, mes0 = divmod(indice, 12)
    mes = mes0 + 1
    return date(ano, mes, min(dia.day, calendar.monthrange(ano, mes)[1]))


def _mais_recente_por_balde(
    datas: Iterable[date], balde: Callable[[date], tuple[int, ...]], quantos: int
) -> set[date]:
    """A copia mais recente de cada balde; fica so a dos `quantos` baldes mais recentes."""
    melhor: dict[tuple[int, ...], date] = {}
    for d in datas:
        chave = balde(d)
        if chave not in melhor or d > melhor[chave]:
            melhor[chave] = d
    escolhidas = sorted(melhor.items(), key=lambda item: item[0], reverse=True)[: max(quantos, 0)]
    return {d for _, d in escolhidas}


def selecionar_para_apagar(
    datas: Iterable[date],
    hoje: date,
    *,
    diarios: int = 7,
    semanais: int = 4,
    mensais: int = 6,
) -> set[date]:
    """Datas de copias que podem ser apagadas.

    Nunca apaga a copia mais recente nem datas futuras (relogio errado, copia de teste).
    """
    todas = set(datas)
    passadas = {d for d in todas if d <= hoje}
    if not passadas:
        return set()

    mantidas = {d for d in passadas if (hoje - d).days < diarios}

    fim_semanal = hoje - timedelta(days=max(diarios, 0))
    inicio_semanal = fim_semanal - timedelta(days=max(semanais, 0) * 7)
    janela_semanal = {d for d in passadas if inicio_semanal < d <= fim_semanal}
    mantidas |= _mais_recente_por_balde(
        janela_semanal, lambda d: (d.isocalendar().year, d.isocalendar().week), semanais
    )

    inicio_mensal = _menos_meses(inicio_semanal, max(mensais, 0))
    janela_mensal = {d for d in passadas if inicio_mensal < d <= inicio_semanal}
    mantidas |= _mais_recente_por_balde(janela_mensal, lambda d: (d.year, d.month), mensais)

    mantidas.add(max(passadas))
    return passadas - mantidas


def mais_antigas_que(datas: Iterable[date], hoje: date, meses: int = 6) -> set[date]:
    """Datas estritamente anteriores a `hoje` menos `meses` meses (`midias-removidas/<data>/`)."""
    corte = _menos_meses(hoje, meses)
    return {d for d in set(datas) if d < corte}
