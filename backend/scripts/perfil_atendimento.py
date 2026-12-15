"""Comandos da equipe sobre o perfil de atendimento das lojas (nao ha tela para o `--ver`).

    cd backend
    uv run python scripts/perfil_atendimento.py --ver --email dono@loja.com [--versao N]
    uv run python scripts/perfil_atendimento.py --recusar --email dono@loja.com --motivo "..."
    uv run python scripts/perfil_atendimento.py --mensagem <uuid-da-mensagem>

Desde a spec 045 o perfil que o dono envia vale na hora, sem teste: a equipe nao aprova nada, so
consulta e, se preciso, derruba. O envio exige o aceite do dono e guarda quem enviou e quando;
estes comandos servem para provar, diante de uma resposta ruim da IA, que a frase saiu da
configuracao da loja.

`--ver` imprime a versao em uso da loja (ou a `--versao N`): quem enviou, quando passou a valer,
o aceite (data e texto), as respostas do formulario e o texto exato que entra no prompt.
`--recusar` derruba a versao em uso (exige `--motivo`): ela fica `recusado` e volta a aprovada
anterior, ou o padrao da Power se nao houver. `--mensagem` mostra a versao do perfil que valia
naquela resposta da IA (`mensagens.perfil_versao_id`), com o formulario e o aceite. Roda na VPS,
como o `liberar_loja.py` (mesmo `.env`).

Saida 0 ok; 1 nao achou (e-mail, versao, perfil em uso ou mensagem); 2 uso invalido. Usa o banco
das settings (`DATABASE_URL`) ou `--database-url`.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.adapters.outbound.db.onboarding import SituacaoLojasSql  # noqa: E402
from app.adapters.outbound.db.perfil_atendimento import RepositorioPerfisSql  # noqa: E402
from app.adapters.outbound.db.session import criar_engine, criar_session_factory  # noqa: E402
from app.application.agente.prompt import bloco_voz  # noqa: E402
from app.application.config.modelos import ErrosDeValidacao  # noqa: E402
from app.application.onboarding.portas import ResumoLoja  # noqa: E402
from app.application.perfil_atendimento.casos_de_uso import (  # noqa: E402
    CasosPerfilEquipe,
    SemPerfilEmUso,
)
from app.application.perfil_atendimento.portas import MensagemNaoEncontrada  # noqa: E402
from app.domain.perfil_atendimento import (  # noqa: E402
    TEXTO_ACEITE,
    PerfilAtendimento,
    TransicaoPerfilInvalida,
    VersaoPerfil,
)
from app.infra.relogio import RelogioParedeSistema  # noqa: E402
from app.infra.settings import get_settings  # noqa: E402

FUSO = ZoneInfo("America/Sao_Paulo")
SEM_VALOR = "—"
SEM_ACEITE = "sem aceite (versão anterior à regra)"


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Vê o perfil de atendimento em uso, derruba e prova a versão de uma resposta."
    )
    acao = parser.add_mutually_exclusive_group(required=True)
    acao.add_argument(
        "--ver", action="store_true", help="versão em uso (quem enviou, aceite, formulário, prompt)"
    )
    acao.add_argument(
        "--recusar",
        action="store_true",
        help="derruba a versão em uso: volta a anterior, ou o padrão (exige --motivo)",
    )
    acao.add_argument(
        "--mensagem",
        metavar="UUID",
        type=UUID,
        help="que versão do perfil valia nessa resposta da IA",
    )
    parser.add_argument("--email", default=None, help="e-mail do dono da loja")
    parser.add_argument("--versao", type=int, default=None, help="com --ver: o número da versão")
    parser.add_argument("--motivo", default=None, help="com --recusar: o que está errado")
    parser.add_argument("--database-url", default=None)
    return parser


def analisar(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Le os argumentos e confere as combinacoes (erro de uso sai com codigo 2)."""
    parser = criar_parser()
    args = parser.parse_args(argv)
    if (args.ver or args.recusar) and not args.email:
        parser.error("--email é obrigatório com --ver e --recusar")
    if args.mensagem is not None and args.email:
        parser.error("--mensagem não usa --email (a mensagem já diz a loja)")
    if args.recusar and not (args.motivo or "").strip():
        parser.error('--recusar exige --motivo "..."')
    if args.motivo is not None and not args.recusar:
        parser.error("--motivo só vale junto com --recusar")
    if args.versao is not None and not args.ver:
        parser.error("--versao só vale junto com --ver")
    return args


# --- saida -------------------------------------------------------------------------------------


def formatar_data(momento: datetime | None) -> str:
    if momento is None:
        return SEM_VALOR
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=UTC)
    return momento.astimezone(FUSO).strftime("%d/%m/%Y %H:%M")


def _lista(itens: Sequence[str]) -> str:
    return ", ".join(itens) if itens else SEM_VALOR


def _imprimir_respostas(versao: VersaoPerfil) -> None:
    r = versao.respostas
    print("Respostas do questionário:")
    print(f"  Tom de partida: {r.tom.value}")
    print(f"  Emojis: {r.emoji.value}")
    print(f"  Ritmo: {r.ritmo.value}")
    print(f"  Rapport: {'sim' if r.rapport else 'não'}")
    print(f"  Diferenciais: {_lista([d.value for d in sorted(r.diferenciais)])}")
    print(f"  Diferenciais extras: {_lista(r.diferenciais_extras)}")
    print(f"  Expressões: {_lista(r.expressoes)}")
    print(f"  Cumprimentos: {_lista(r.cumprimentos)}")
    print(f"  Despedidas: {_lista(r.despedidas)}")
    print("  Frases de exemplo:")
    for frase in r.frases or ("",):
        print(f"    - {frase or SEM_VALOR}")


def _imprimir_versao(loja: ResumoLoja | None, ativo: bool | None, versao: VersaoPerfil) -> None:
    if loja is not None:
        print(f"Loja: {loja.nome}")
        print(f"Dono: {loja.email_dono or SEM_VALOR}")
    if ativo is not None:
        print(f"Perfil ligado pela loja: {'sim' if ativo else 'não'}")
    print(f"Versão: v{versao.numero}")
    print(f"Situação: {versao.situacao.value}")
    print(f"Enviada em: {formatar_data(versao.criado_em)}")
    print(f"Enviada por: {versao.enviado_por_email or SEM_VALOR}")
    print(f"Em uso desde: {formatar_data(versao.aprovado_em)}")
    if versao.aceite_em is None:
        print(f"Aceite: {SEM_ACEITE}")
    else:
        print(f"Aceite em: {formatar_data(versao.aceite_em)}")
        print(f"Texto aceito: {versao.aceite_texto or TEXTO_ACEITE}")
    if versao.motivo_recusa:
        print(f"Motivo de ter sido derrubada: {versao.motivo_recusa}")
    print()
    _imprimir_respostas(versao)
    print()
    print("Texto que entra no prompt do agente:")
    perfil = PerfilAtendimento(respostas=versao.respostas)
    for linha in bloco_voz(perfil).splitlines():
        print(f"  | {linha}" if linha else "  |")


# --- execucao ----------------------------------------------------------------------------------


async def rodar(args: argparse.Namespace, equipe: CasosPerfilEquipe, situacoes: Any) -> int:
    """Executa a acao pedida. Devolve o codigo de saida (ver o topo do arquivo).

    `situacoes` e a porta de lojas do onboarding (`listar`, `por_email`).
    """
    lojas: Mapping[UUID, ResumoLoja] = {loja.loja_id: loja for loja in await situacoes.listar()}
    try:
        if args.mensagem is not None:
            versao = await equipe.versao_da_mensagem(args.mensagem)
            if versao is None:
                print(
                    f"A mensagem {args.mensagem} saiu sem perfil de atendimento: valia o padrão "
                    "da Power (ou ela é anterior ao registro da versão)."
                )
                return 0
            print(f"Mensagem: {args.mensagem}")
            print("Perfil que valia nessa resposta:")
            _imprimir_versao(lojas.get(versao.loja_id), None, versao)
            return 0
        email = args.email.strip().lower()
        loja_id: UUID | None = await situacoes.por_email(email)
        if loja_id is None:
            print(f"Erro: nenhuma loja com o e-mail {email}.", file=sys.stderr)
            return 1
        if args.ver:
            versao = await equipe.ver(loja_id, args.versao)
            if versao is None:
                if args.versao is not None:
                    print(f"Erro: a loja não tem a versão v{args.versao}.", file=sys.stderr)
                else:
                    print(
                        "Erro: a loja não tem perfil em uso (use --versao N para ver uma antiga).",
                        file=sys.stderr,
                    )
                return 1
            estado = await equipe.estado(loja_id)
            _imprimir_versao(lojas.get(loja_id), estado.ativo, versao)
        else:
            estado = await equipe.derrubar(loja_id, args.motivo)
            if estado.vigente is None:
                destino = "o atendimento padrão da Power"
            else:
                destino = f"a versão v{estado.vigente.numero}"
            print(f"Perfil de {email} derrubado. Volta a valer {destino}.")
    except SemPerfilEmUso as exc:
        print(f"Erro: {exc}.", file=sys.stderr)
        return 1
    except MensagemNaoEncontrada as exc:
        print(f"Erro: {exc}.", file=sys.stderr)
        return 1
    except TransicaoPerfilInvalida as exc:
        print(f"Erro: {exc}.", file=sys.stderr)
        return 1
    except ErrosDeValidacao as exc:
        print(f"Erro: {exc}.", file=sys.stderr)
        return 2
    return 0


async def executar(argv: Sequence[str] | None = None, database_url: str | None = None) -> int:
    args = analisar(argv)
    url = database_url or args.database_url or get_settings().database_url
    engine = criar_engine(url)
    try:
        async with criar_session_factory(engine)() as session:
            try:
                equipe = CasosPerfilEquipe(RepositorioPerfisSql(session), RelogioParedeSistema())
                codigo = await rodar(args, equipe, SituacaoLojasSql(session))
                await session.commit()
                return codigo
            except BaseException:
                await session.rollback()
                raise
    finally:
        await engine.dispose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(executar()))
