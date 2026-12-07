"""Analise da qualidade da IA nas conversas reais (spec 013): roda ou refaz um dia por comando.

    cd backend
    uv run python scripts/qualidade.py --analisar               # ontem (Brasilia)
    uv run python scripts/qualidade.py --analisar --dia 2026-12-06

O cron do worker ja analisa o dia anterior as 04h (Brasilia); use este comando para um dia
perdido ou para refazer um dia depois de ajustar um limite (`QUALIDADE_*`). Refazer substitui o
resultado do dia e mantem as marcacoes "nao e erro". Nao chama nenhuma LLM e nao tem custo.
Imprime quantas conversas analisou. Saida 0 ok; 2 erro de uso (data invalida, hoje ou futuro).
Usa o banco das settings (`DATABASE_URL`) ou `--database-url`.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.adapters.outbound.db.session import criar_engine, criar_session_factory  # noqa: E402
from app.infra import composicao  # noqa: E402
from app.infra.ganchos.qualidade import hoje_em_brasilia, ontem_em_brasilia  # noqa: E402
from app.infra.settings import get_settings  # noqa: E402


def _data(texto: str) -> date:
    try:
        return date.fromisoformat(texto)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"data inválida: {texto!r} (use AAAA-MM-DD)") from exc


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Analisa a qualidade da IA num dia.")
    parser.add_argument(
        "--analisar", action="store_true", required=True, help="analisa (ou refaz) o dia"
    )
    parser.add_argument(
        "--dia", type=_data, default=None, help="AAAA-MM-DD em Brasília (padrão: ontem)"
    )
    parser.add_argument("--database-url", default=None)
    return parser


def analisar(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Le os argumentos (erro de uso sai com codigo 2)."""
    return criar_parser().parse_args(argv)


def dia_pedido(args: argparse.Namespace, agora: datetime) -> date:
    return args.dia or ontem_em_brasilia(agora)


async def rodar(
    args: argparse.Namespace,
    analisar_dia: Callable[[date], Awaitable[int]],
    agora: datetime,
) -> int:
    """Analisa o dia pedido. Devolve o codigo de saida (0 ok, 2 dia que ainda nao terminou)."""
    dia = dia_pedido(args, agora)
    if dia >= hoje_em_brasilia(agora):
        print(f"Erro: o dia {dia.isoformat()} ainda não terminou em Brasília.", file=sys.stderr)
        return 2
    analisadas = await analisar_dia(dia)
    print(f"{dia.isoformat()}: {analisadas} conversa(s) analisada(s).")
    return 0


async def executar(argv: Sequence[str] | None = None, database_url: str | None = None) -> int:
    args = analisar(argv)
    settings = get_settings()
    engine = criar_engine(database_url or args.database_url or settings.database_url)
    try:
        caso = composicao.criar_analise_de_qualidade(criar_session_factory(engine), settings)
        return await rodar(args, caso, datetime.now(UTC))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(executar()))
