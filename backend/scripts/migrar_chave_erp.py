"""Transicao da spec 025: copia a chave do Mercado Phone do `.env` para cada loja com ERP.

    cd backend
    uv run python scripts/migrar_chave_erp.py --simular
    uv run python scripts/migrar_chave_erp.py

Le `MERCADOPHONE_API_KEY` (link MCP, token `mpl_` ou chave `mpk_`) do ambiente ou do `.env` da
raiz, direto (as settings deixaram de ter o campo). Grava a chave CIFRADA (com a
`CHAVE_MESTRA_SEGREDOS`) em toda loja que tem conexao com o ERP (`conexao_erp`) e ainda nao tem
chave propria. Quem ja tem chave nao e tocado: rodar de novo e seguro. Roda uma vez, no deploy,
antes de tirar a chave do `.env`; depois cada loja cola a sua em Ajustes.

`--simular` mostra o que faria, sem gravar. A chave nunca e impressa. Saida 0 ok; 2 configuracao
(sem `MERCADOPHONE_API_KEY`, chave nao reconhecida ou sem chave mestra; nada e gravado).
Usa o banco das settings (`DATABASE_URL`) ou `--database-url`.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from dotenv import dotenv_values

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from sqlalchemy import select  # noqa: E402

from app.adapters.outbound.cripto.fernet import CofreFernet  # noqa: E402
from app.adapters.outbound.db.credencial_erp import RepositorioCredencialErpSql  # noqa: E402
from app.adapters.outbound.db.models import ConexaoErpRow, CredencialErpRow  # noqa: E402
from app.adapters.outbound.db.session import criar_engine, criar_session_factory  # noqa: E402
from app.application.config.credencial_erp import CofreIndisponivel  # noqa: E402
from app.domain.credencial_erp import (  # noqa: E402
    CredencialInvalida,
    CredencialMercadoPhone,
    interpretar_credencial,
)
from app.infra.settings import get_settings  # noqa: E402

VARIAVEL_CHAVE = "MERCADOPHONE_API_KEY"
VARIAVEL_MESTRA = "CHAVE_MESTRA_SEGREDOS"
ENV_RAIZ = BACKEND.parent / ".env"

MENSAGEM_SEM_MESTRA = (
    f"{VARIAVEL_MESTRA} ausente ou invalida: gere a chave mestra e ponha no .env antes. "
    'Para gerar: python -c "from cryptography.fernet import Fernet; '
    'print(Fernet.generate_key().decode())"'
)


def carregar_ambiente() -> Mapping[str, str]:
    """O `.env` da raiz, sobreposto pelas variaveis do ambiente (o ambiente vence)."""
    valores = {k: v for k, v in dotenv_values(ENV_RAIZ).items() if v is not None}
    valores.update(os.environ)
    return valores


def _credencial(ambiente: Mapping[str, str]) -> CredencialMercadoPhone | None:
    """None se faltar ou nao for reconhecida; o motivo vai para o stderr, sem a chave."""
    bruto = ambiente.get(VARIAVEL_CHAVE, "").strip()
    if not bruto:
        print(f"Erro: {VARIAVEL_CHAVE} nao esta no ambiente nem no .env da raiz.", file=sys.stderr)
        return None
    try:
        return interpretar_credencial(bruto)
    except CredencialInvalida:
        print(
            f"Erro: {VARIAVEL_CHAVE} nao e um link MCP, token mpl_ nem chave mpk_ do Mercado "
            "Phone. Nada foi gravado.",
            file=sys.stderr,
        )
        return None


def _cofre(ambiente: Mapping[str, str]) -> CofreFernet | None:
    cofre = CofreFernet(ambiente.get(VARIAVEL_MESTRA))
    try:
        cofre.cifrar("teste")  # chave mestra ausente ou malformada
    except CofreIndisponivel:
        return None
    return cofre


async def migrar(
    database_url: str, credencial: CredencialMercadoPhone, cofre: CofreFernet, *, simular: bool
) -> tuple[int, int]:
    """Devolve (lojas que receberam a chave, lojas que ja tinham). Uma transacao so."""
    engine = criar_engine(database_url)
    try:
        async with criar_session_factory(engine)() as session:
            try:
                com_conexao = set((await session.execute(select(ConexaoErpRow.loja_id))).scalars())
                com_chave = set((await session.execute(select(CredencialErpRow.loja_id))).scalars())
                novas = sorted(com_conexao - com_chave, key=str)
                repo = RepositorioCredencialErpSql(session, cofre)
                if not simular:
                    for loja_id in novas:
                        await repo.salvar(loja_id, credencial)
                    await session.commit()
                return len(novas), len(com_conexao & com_chave)
            except BaseException:
                await session.rollback()
                raise
    finally:
        await engine.dispose()


async def executar(
    argv: Sequence[str] | None = None,
    database_url: str | None = None,
    *,
    ambiente: Mapping[str, str] | None = None,
) -> int:
    parser = argparse.ArgumentParser(
        description="Copia a chave do Mercado Phone do .env para as lojas que ja tem ERP."
    )
    parser.add_argument("--simular", action="store_true", help="mostra o que faria, sem gravar")
    parser.add_argument("--database-url", default=None)
    args = parser.parse_args(argv)
    ambiente = carregar_ambiente() if ambiente is None else ambiente

    cofre = _cofre(ambiente)
    if cofre is None:
        print(f"Erro: {MENSAGEM_SEM_MESTRA}", file=sys.stderr)
        return 2
    credencial = _credencial(ambiente)
    if credencial is None:
        return 2

    url = database_url or args.database_url or get_settings().database_url
    novas, ja_tinham = await migrar(url, credencial, cofre, simular=args.simular)
    prefixo = "Simulação (nada foi gravado): " if args.simular else ""
    print(
        f"{prefixo}{novas} novas, {ja_tinham} já tinham a chave própria ({credencial.mascarada()})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(executar()))
