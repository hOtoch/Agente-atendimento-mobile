"""Decide quais copias do backup (no R2) apagar. Chamado por `infra/prod/backup.sh`.

    rclone lsf r2cripto:banco | python3 scripts/backup_retencao.py --tipo banco --hoje 2026-12-11
    rclone lsf --dirs-only r2cripto:midias-removidas \
        | python3 scripts/backup_retencao.py --tipo midias-removidas --hoje 2026-12-11

Le os nomes no stdin (um por linha) e imprime, um por linha, os que devem ser apagados.
- `banco`: nomes `AAAA-MM-DD.dump`; regra 7 diarios + 4 semanais + 6 mensais
  (`app.domain.retencao_backup`).
- `midias-removidas`: nomes `AAAA-MM-DD/`; apaga o que for mais antigo que 6 meses.
O que nao casa com o formato (inclusive `.dump.parcial`) e ignorado: nunca e apagado por aqui.
So biblioteca padrao: roda com o `python3` da VPS.
Saida: 0 ok, 2 uso (tipo ou data invalidos).
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.retencao_backup import mais_antigas_que, selecionar_para_apagar  # noqa: E402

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
