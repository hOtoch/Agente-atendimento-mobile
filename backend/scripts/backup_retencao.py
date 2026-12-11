"""Decide quais copias do backup (no R2) apagar. Chamado por `infra/prod/backup.sh`.

    rclone lsf r2cripto:banco | python3 scripts/backup_retencao.py --tipo banco --hoje 2026-12-11
    rclone lsf --dirs-only r2cripto:midias-removidas \
        | python3 scripts/backup_retencao.py --tipo midias-removidas --hoje 2026-12-11

Le os nomes no stdin (um por linha) e imprime, um por linha, os que devem ser apagados.
- `banco`: nomes `AAAA-MM-DD.dump`; regra 7 diarios + 4 semanais + 6 mensais
  (`selecionar_para_apagar`, abaixo).
- `midias-removidas`: nomes `AAAA-MM-DD/`; apaga o que for mais antigo que 6 meses.
O que nao casa com o formato (inclusive `.dump.parcial`) e ignorado: nunca e apagado por aqui.
So biblioteca padrao: roda com o `python3` da VPS.
Saida: 0 ok, 2 uso (tipo ou data invalidos).

Fica em scripts/ e nao em app/domain/ de proposito: o CD trata app/domain/ como "conversa da IA"
e rodaria o roteiro pago a cada mudanca aqui (decisao do dono, 2026-12-11, spec 027).

Regra de retencao:
Retencao dos backups no R2 (spec 027): quais copias apagar.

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

import argparse
import calendar
import re
import sys
from collections.abc import Callable, Iterable, Sequence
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


PADRAO_BANCO = re.compile(r"^(\d{4}-\d{2}-\d{2})\.dump$")
PADRAO_MIDIAS = re.compile(r"^(\d{4}-\d{2}-\d{2})/?$")


def _data(texto: str) -> date | None:
    try:
        return date.fromisoformat(texto)
    except ValueError:
        return None


def nomes_a_apagar(tipo: str, nomes: Sequence[str], hoje: date) -> list[str]:
    """Nomes (como chegaram) que devem ser apagados, em ordem."""
    padrao = PADRAO_BANCO if tipo == "banco" else PADRAO_MIDIAS
    por_data: dict[date, str] = {}
    for bruto in nomes:
        casou = padrao.match(bruto.strip())
        if casou and (d := _data(casou.group(1))) is not None:
            por_data[d] = bruto.strip()
    if tipo == "banco":
        sair = selecionar_para_apagar(por_data, hoje)
    else:
        sair = mais_antigas_que(por_data, hoje, meses=6)
    return [por_data[d] for d in sorted(sair)]


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0] if __doc__ else None)
    ap.add_argument("--tipo", required=True, choices=["banco", "midias-removidas"])
    ap.add_argument("--hoje", required=True, help="AAAA-MM-DD (data de Brasilia)")
    args = ap.parse_args(argv)
    hoje = _data(args.hoje)
    if hoje is None:
        print(f"--hoje invalido: {args.hoje!r} (use AAAA-MM-DD)", file=sys.stderr)
        return 2
    for nome in nomes_a_apagar(args.tipo, sys.stdin.read().splitlines(), hoje):
        print(nome)
    return 0


if __name__ == "__main__":
    sys.exit(main())
