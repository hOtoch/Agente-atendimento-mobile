"""Marca e desmarca quem e da equipe (acesso a tela "Qualidade da IA"; nao ha tela de admin).

    cd backend
    uv run python scripts/equipe.py --listar
    uv run python scripts/equipe.py --marcar --email voce@empresa.com
    uv run python scripts/equipe.py --desmarcar --email voce@empresa.com

`--listar` mostra os logins marcados como equipe (e a loja de cada um). Desmarcar vale na proxima
requisicao do login (a marca e lida do banco a cada chamada, nao fica na sessao).
Saida 0 ok; 2 e-mail inexistente ou erro de uso. Usa o banco das settings (`DATABASE_URL`) ou
`--database-url`.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.adapters.outbound.auth.usuarios import RepositorioUsuariosSql  # noqa: E402
from app.adapters.outbound.db.session import criar_engine, criar_session_factory  # noqa: E402
from app.application.auth.contas import UsuarioNaoEncontrado  # noqa: E402
from app.application.auth.equipe import GerirEquipe  # noqa: E402
from app.infra.settings import get_settings  # noqa: E402


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Lista, marca e desmarca a equipe.")
    acao = parser.add_mutually_exclusive_group(required=True)
    acao.add_argument("--listar", action="store_true", help="logins marcados como equipe")
    acao.add_argument("--marcar", action="store_true", help="o login passa a ser da equipe")
    acao.add_argument("--desmarcar", action="store_true", help="o login deixa de ser da equipe")
    parser.add_argument("--email", default=None, help="e-mail do login")
    parser.add_argument("--database-url", default=None)
    return parser


def analisar(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Le os argumentos e confere as combinacoes (erro de uso sai com codigo 2)."""
    parser = criar_parser()
    args = parser.parse_args(argv)
    if not args.listar and not args.email:
        parser.error("--email é obrigatório com --marcar e --desmarcar")
    return args


async def rodar(args: argparse.Namespace, casos: GerirEquipe) -> int:
    """Executa a acao pedida. Devolve o codigo de saida (0 ok, 2 e-mail inexistente)."""
    try:
        if args.listar:
            membros = await casos.listar()
            if not membros:
                print("Ninguém marcado como equipe.")
            for usuario in membros:
                print(f"{usuario.email}  ({usuario.loja_nome})")
        elif args.marcar:
            await casos.marcar(args.email)
            print(f"{args.email.strip().lower()} agora é da equipe.")
        else:
            await casos.desmarcar(args.email)
            print(f"{args.email.strip().lower()} não é mais da equipe.")
    except UsuarioNaoEncontrado as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2
    return 0


async def executar(argv: Sequence[str] | None = None, database_url: str | None = None) -> int:
    args = analisar(argv)
    url = database_url or args.database_url or get_settings().database_url
    engine = criar_engine(url)
    try:
        async with criar_session_factory(engine)() as session:
            try:
                codigo = await rodar(args, GerirEquipe(RepositorioUsuariosSql(session)))
                if codigo == 0:
                    await session.commit()
                else:
                    await session.rollback()
                return codigo
            except BaseException:
                await session.rollback()
                raise
    finally:
        await engine.dispose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(executar()))
