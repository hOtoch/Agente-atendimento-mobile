"""O deploy precisa rodar o roteiro real (pago) da Power? So se o agente mudou.

    uv run python scripts/precisa_regressao.py --repo .. --de <commit no ar> --para <commit novo>

O roteiro real so muda de resultado quando muda o que a IA faz: prompt, ferramentas, dominio,
adaptadores e porta da LLM ou o proprio roteiro. Deploy so de painel, canal ou infra pula.
Sem saber o que esta no ar (primeiro deploy, release legado, commit fora do repo), roda.

Imprime `RODAR: <motivo>` ou `PULAR: <motivo>` e sai com `RODAR` (0) ou `PULAR` (10); 2 e uso.
O modelo da LLM vem do `.env` local e nao entra no git: trocou o modelo, rode com
`deploy.ps1 -ForcarRegressao`.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

RODAR = 0
PULAR = 10

CAMINHOS_DO_AGENTE: tuple[str, ...] = (
    "backend/app/application/agente/",
    "backend/app/domain/",
    "backend/app/adapters/outbound/llm/",
    "backend/app/application/llm.py",
    "backend/evals/",
)
"""Prefixos que mudam o comportamento da IA (ou o roteiro que a avalia)."""

MAX_LISTADOS = 5


@dataclass(frozen=True, slots=True)
class Decisao:
    roda: bool
    motivo: str


def decidir(arquivos: Sequence[str]) -> Decisao:
    """Roda se algum arquivo alterado estiver num caminho do agente."""
    do_agente = [a for a in arquivos if a.startswith(CAMINHOS_DO_AGENTE)]
    if do_agente:
        listados = ", ".join(do_agente[:MAX_LISTADOS])
        resto = len(do_agente) - MAX_LISTADOS
        extra = f" e mais {resto}" if resto > 0 else ""
        return Decisao(True, f"o agente mudou ({listados}{extra})")
    if not arquivos:
        return Decisao(False, "nenhum arquivo mudou desde o commit no ar")
    return Decisao(False, f"{len(arquivos)} arquivo(s) mudaram, nenhum do agente")


def arquivos_alterados(repo: Path, de: str, para: str) -> list[str] | None:
    """Arquivos entre `de` e `para`; None se o git nao conhece algum dos dois."""
    r = subprocess.run(
        ["git", "-C", str(repo), "diff", "--name-only", f"{de}..{para}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if r.returncode != 0:
        return None
    return [linha for linha in r.stdout.splitlines() if linha.strip()]


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="O deploy precisa rodar o roteiro real?")
    p.add_argument("--repo", type=Path, required=True, help="raiz do repositorio git")
    p.add_argument("--de", default="", help="commit no ar (vazio: desconhecido)")
    p.add_argument("--para", required=True, help="commit que vai para o ar")
    args = p.parse_args(argv)

    if not args.de:
        decisao = Decisao(True, "nao sei qual commit esta no ar")
    else:
        arquivos = arquivos_alterados(args.repo, args.de, args.para)
        decisao = (
            Decisao(True, f"commit no ar ({args.de}) desconhecido no repositorio")
            if arquivos is None
            else decidir(arquivos)
        )
    print(f"{'RODAR' if decisao.roda else 'PULAR'}: {decisao.motivo}")
    return RODAR if decisao.roda else PULAR


if __name__ == "__main__":
    sys.exit(main())
