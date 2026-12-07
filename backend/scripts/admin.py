"""Cria e gerencia os logins de admin geral da plataforma (sem loja; nao ha tela para isso).

    cd backend
    uv run python scripts/admin.py --criar --email voce@empresa.com
    uv run python scripts/admin.py --listar
    uv run python scripts/admin.py --desativar --email voce@empresa.com
    uv run python scripts/admin.py --reativar --email voce@empresa.com

`--criar` imprime a senha provisoria uma unica vez (o login a troca no primeiro acesso).
`--desativar` tira o acesso na proxima requisicao e encerra as sessoes abertas; so mexe em
login de admin (login de loja e e-mail inexistente saem com erro).
Saida 0 ok; 2 e-mail ja cadastrado, e-mail que nao e de admin ou erro de uso. Usa o banco das
settings (`DATABASE_URL`) ou `--database-url`; as sessoes ficam no Redis das settings.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from redis.asyncio import Redis  # noqa: E402

from app.adapters.outbound.auth.hasher import HasherSenhaArgon2  # noqa: E402
from app.adapters.outbound.auth.sessoes import SessoesRedis  # noqa: E402
from app.adapters.outbound.auth.usuarios import RepositorioUsuariosSql  # noqa: E402
from app.adapters.outbound.db.session import criar_engine, criar_session_factory  # noqa: E402
from app.application.auth.admin import GerirAdmins  # noqa: E402
from app.application.auth.contas import EmailJaCadastrado, UsuarioNaoEncontrado  # noqa: E402
from app.infra.settings import get_settings  # noqa: E402


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Cria, lista, desativa e reativa admins gerais.")
    acao = parser.add_mutually_exclusive_group(required=True)
    acao.add_argument("--criar", action="store_true", help="novo login de admin (sem loja)")
    acao.add_argument("--listar", action="store_true", help="logins de admin")
    acao.add_argument("--desativar", action="store_true", help="tira o acesso e derruba sessoes")
    acao.add_argument("--reativar", action="store_true", help="devolve o acesso")
    parser.add_argument("--email", default=None, help="e-mail do login")
    parser.add_argument("--database-url", default=None)
    return parser


def analisar(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Le os argumentos e confere as combinacoes (erro de uso sai com codigo 2)."""
    parser = criar_parser()
    args = parser.parse_args(argv)
    if not args.listar and not args.email:
        parser.error("--email é obrigatório com --criar, --desativar e --reativar")
    return args


async def rodar(args: argparse.Namespace, casos: GerirAdmins) -> int:
    """Executa a acao pedida. Devolve o codigo de saida (0 ok, 2 erro de e-mail)."""
    try:
        if args.listar:
            admins = await casos.listar()
            if not admins:
                print("Nenhum admin cadastrado.")
            for usuario in admins:
                print(f"{usuario.email}  ({'ativo' if usuario.ativo else 'desativado'})")
        elif args.criar:
            conta = await casos.criar(args.email)
            print(f"Admin criado: {conta.usuario.email}")
            print(f"Senha provisória (aparece só desta vez): {conta.senha}")
        elif args.desativar:
            await casos.desativar(args.email)
            print(f"{args.email.strip().lower()} desativado (as sessões foram encerradas).")
        else:
            await casos.reativar(args.email)
            print(f"{args.email.strip().lower()} reativado.")
    except (EmailJaCadastrado, UsuarioNaoEncontrado) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2
    return 0


async def executar(argv: Sequence[str] | None = None, database_url: str | None = None) -> int:
    args = analisar(argv)
    settings = get_settings()
    url = database_url or args.database_url or settings.database_url
    engine = criar_engine(url)
    redis = Redis.from_url(settings.redis_url)
    try:
        async with criar_session_factory(engine)() as session:
            try:
                casos = GerirAdmins(
                    RepositorioUsuariosSql(session),
                    HasherSenhaArgon2(),
                    SessoesRedis(redis, ttl_s=settings.sessao_ttl_horas * 3600),
                )
                codigo = await rodar(args, casos)
                if codigo == 0:
                    await session.commit()
                else:
                    await session.rollback()
                return codigo
            except BaseException:
                await session.rollback()
                raise
    finally:
        await redis.aclose()
        await engine.dispose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(executar()))
