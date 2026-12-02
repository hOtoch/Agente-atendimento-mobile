"""Comandos da equipe sobre a liberacao do agente de cada loja (nao ha tela de admin).

    cd backend
    uv run python scripts/liberar_loja.py --listar
    uv run python scripts/liberar_loja.py --ver --email dono@loja.com
    uv run python scripts/liberar_loja.py --liberar --email dono@loja.com [--forcar]
    uv run python scripts/liberar_loja.py --suspender --email dono@loja.com

`--listar` mostra loja, e-mail do dono, situacao e quando o onboarding foi enviado;
`--ver` imprime a situacao e as respostas de "Sobre o seu negocio" (para a reuniao);
`--liberar` so aceita loja que ja enviou o onboarding (sem envio, exige `--forcar`);
`--suspender` pausa a IA numa loja liberada. Saida 0 ok; 1 e-mail nao encontrado;
2 transicao invalida (ou liberar sem envio e sem `--forcar`).
Usa o banco das settings (`DATABASE_URL`) ou `--database-url`.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.adapters.outbound.db.onboarding import (  # noqa: E402
    RepositorioOnboardingSql,
    SituacaoLojasSql,
)
from app.adapters.outbound.db.session import criar_engine, criar_session_factory  # noqa: E402
from app.application.auth.contas import UsuarioNaoEncontrado  # noqa: E402
from app.application.config.modelos import LojaNaoEncontrada  # noqa: E402
from app.application.onboarding.casos_de_uso import CasosLiberacao  # noqa: E402
from app.application.onboarding.portas import ResumoLoja  # noqa: E402
from app.domain.onboarding import (  # noqa: E402
    ROTULOS_ABA,
    Aba,
    CanalAtendimento,
    Condicao,
    Erp,
    FaixaAtendimentos,
    FaixaTicket,
    FaixaVendedores,
    LiberacaoSemEnvio,
    Marca,
    Objetivo,
    RespostasNegocio,
    SituacaoAgente,
    TransicaoInvalida,
)
from app.infra.settings import get_settings  # noqa: E402

FUSO = ZoneInfo("America/Sao_Paulo")
SEM_VALOR = "—"

ROTULOS_SITUACAO: Mapping[SituacaoAgente, str] = {
    SituacaoAgente.AGUARDANDO_ONBOARDING: "Aguardando onboarding",
    SituacaoAgente.AGUARDANDO_LIBERACAO: "Aguardando liberação",
    SituacaoAgente.LIBERADO: "Liberado",
    SituacaoAgente.SUSPENSO: "Suspenso",
}

_ATENDIMENTOS: Mapping[FaixaAtendimentos, str] = {
    FaixaAtendimentos.ATE_100: "até 100",
    FaixaAtendimentos.DE_100_A_500: "100 a 500",
    FaixaAtendimentos.DE_500_A_2000: "500 a 2.000",
    FaixaAtendimentos.MAIS_DE_2000: "mais de 2.000",
}
_VENDEDORES: Mapping[FaixaVendedores, str] = {
    FaixaVendedores.UM: "1",
    FaixaVendedores.DE_2_A_5: "2 a 5",
    FaixaVendedores.DE_6_A_10: "6 a 10",
    FaixaVendedores.MAIS_DE_10: "mais de 10",
}
_CONDICAO: Mapping[Condicao, str] = {
    Condicao.NOVOS: "novos",
    Condicao.SEMINOVOS: "seminovos",
    Condicao.AMBOS: "novos e seminovos",
}
_MARCAS: Mapping[Marca, str] = {
    Marca.APPLE: "Apple",
    Marca.SAMSUNG: "Samsung",
    Marca.MOTOROLA: "Motorola",
    Marca.XIAOMI: "Xiaomi",
    Marca.OUTRAS: "outras",
}
_TICKET: Mapping[FaixaTicket, str] = {
    FaixaTicket.ATE_1500: "até R$ 1.500",
    FaixaTicket.DE_1500_A_3000: "R$ 1.500 a 3.000",
    FaixaTicket.DE_3000_A_6000: "R$ 3.000 a 6.000",
    FaixaTicket.MAIS_DE_6000: "mais de R$ 6.000",
}
_ERP: Mapping[Erp, str] = {
    Erp.MERCADO_PHONE: "Mercado Phone",
    Erp.OUTRO: "outro",
    Erp.NENHUM: "nenhum",
}
_CANAIS: Mapping[CanalAtendimento, str] = {
    CanalAtendimento.WHATSAPP: "WhatsApp",
    CanalAtendimento.INSTAGRAM: "Instagram",
    CanalAtendimento.SITE: "site",
    CanalAtendimento.LOJA_FISICA: "loja física",
}
_OBJETIVOS: Mapping[Objetivo, str] = {
    Objetivo.RESPONDER_RAPIDO: "responder mais rápido",
    Objetivo.FORA_DO_HORARIO: "atender fora do horário",
    Objetivo.QUALIFICAR: "qualificar antes do vendedor",
    Objetivo.VENDER_TROCA: "vender mais na troca",
}


def _um[E: StrEnum](rotulos: Mapping[E, str], valor: E | None) -> str:
    return SEM_VALOR if valor is None else rotulos[valor]


def _varios[E: StrEnum](rotulos: Mapping[E, str], valores: frozenset[E]) -> str:
    # na ordem das opcoes do PRD, nao na ordem do conjunto
    escolhidos = [rotulo for opcao, rotulo in rotulos.items() if opcao in valores]
    return ", ".join(escolhidos) if escolhidos else SEM_VALOR


def _erp(r: RespostasNegocio) -> str:
    if r.erp is Erp.OUTRO and r.erp_outro:
        return f"outro: {r.erp_outro.strip()}"
    return _um(_ERP, r.erp)


def _sim_nao(valor: bool | None) -> str:
    return SEM_VALOR if valor is None else "Sim" if valor else "Não"


def perguntas(r: RespostasNegocio) -> list[tuple[str, str]]:
    """Pergunta e resposta, nos mesmos termos do PRD."""
    return [
        (
            "Quantos atendimentos por mês chegam no WhatsApp?",
            _um(_ATENDIMENTOS, r.atendimentos_mes),
        ),
        ("Quantos vendedores atendem clientes?", _um(_VENDEDORES, r.vendedores)),
        ("O que a loja vende?", _um(_CONDICAO, r.condicao)),
        ("Quais marcas?", _varios(_MARCAS, r.marcas)),
        ("Aceita aparelho usado na troca?", _sim_nao(r.aceita_troca)),
        ("Ticket médio", _um(_TICKET, r.ticket_medio)),
        ("Qual sistema (ERP) a loja usa?", _erp(r)),
        ("Onde atende clientes hoje?", _varios(_CANAIS, r.canais)),
        ("O que espera da IA?", _varios(_OBJETIVOS, r.objetivos)),
        ("Qual o maior desafio do atendimento hoje?", (r.desafio or "").strip() or SEM_VALOR),
    ]


def formatar_data(momento: datetime | None) -> str:
    if momento is None:
        return SEM_VALOR
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=UTC)
    return momento.astimezone(FUSO).strftime("%d/%m/%Y %H:%M")


def _tabela(cabecalho: Sequence[str], linhas: Sequence[Sequence[str]]) -> str:
    larguras = [max(len(c[i]) for c in [cabecalho, *linhas]) for i in range(len(cabecalho))]
    return "\n".join(
        "  ".join(celula.ljust(larguras[i]) for i, celula in enumerate(linha)).rstrip()
        for linha in [cabecalho, *linhas]
    )


def _imprimir_lista(lojas: Sequence[ResumoLoja]) -> None:
    if not lojas:
        print("Nenhuma loja cadastrada.")
        return
    linhas = [
        [
            loja.nome,
            loja.email_dono or SEM_VALOR,
            ROTULOS_SITUACAO[loja.situacao],
            formatar_data(loja.enviado_em),
        ]
        for loja in lojas
    ]
    print(_tabela(["Loja", "E-mail do dono", "Situação", "Enviado em"], linhas))


def _imprimir_ver(resumo: ResumoLoja, negocio: RespostasNegocio) -> None:
    print(f"Loja: {resumo.nome}")
    print(f"Dono: {resumo.email_dono or SEM_VALOR}")
    print(f"Situação: {ROTULOS_SITUACAO[resumo.situacao]}")
    print(f"Onboarding enviado em: {formatar_data(resumo.enviado_em)}")
    print()
    print(f"{ROTULOS_ABA[Aba.NEGOCIO]}:")
    for pergunta, resposta in perguntas(negocio):
        print(f"  {pergunta}: {resposta}")


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Lista, libera e suspende o agente das lojas.")
    acao = parser.add_mutually_exclusive_group(required=True)
    acao.add_argument("--listar", action="store_true", help="lojas, situação e data de envio")
    acao.add_argument("--ver", action="store_true", help="respostas de 'Sobre o seu negócio'")
    acao.add_argument("--liberar", action="store_true", help="a IA passa a atender clientes reais")
    acao.add_argument("--suspender", action="store_true", help="a IA para de atender clientes")
    parser.add_argument("--email", default=None, help="e-mail do dono da loja")
    parser.add_argument(
        "--forcar", action="store_true", help="com --liberar: libera mesmo sem envio do onboarding"
    )
    parser.add_argument("--database-url", default=None)
    return parser


def analisar(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Le os argumentos e confere as combinacoes (erro de uso sai com codigo 2)."""
    parser = criar_parser()
    args = parser.parse_args(argv)
    if not args.listar and not args.email:
        parser.error("--email é obrigatório com --ver, --liberar e --suspender")
    if args.forcar and not args.liberar:
        parser.error("--forcar só vale junto com --liberar")
    return args


async def rodar(args: argparse.Namespace, casos: CasosLiberacao) -> int:
    """Executa a acao pedida. Devolve o codigo de saida (0 ok, 1 nao encontrado, 2 transicao)."""
    try:
        if args.listar:
            _imprimir_lista(await casos.listar())
        elif args.ver:
            _imprimir_ver(*await casos.ver(args.email))
        elif args.liberar:
            nova = await casos.liberar(args.email, forcar=args.forcar)
            print(f"Situação de {args.email.strip().lower()}: {ROTULOS_SITUACAO[nova]}.")
        else:
            nova = await casos.suspender(args.email)
            print(f"Situação de {args.email.strip().lower()}: {ROTULOS_SITUACAO[nova]}.")
    except (UsuarioNaoEncontrado, LojaNaoEncontrada) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1
    except LiberacaoSemEnvio:
        print(
            "Erro: a loja ainda não enviou o onboarding. Se a reunião já aconteceu, "
            "rode de novo com --forcar para liberar mesmo assim.",
            file=sys.stderr,
        )
        return 2
    except TransicaoInvalida as exc:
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
                casos = CasosLiberacao(SituacaoLojasSql(session), RepositorioOnboardingSql(session))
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
        await engine.dispose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(executar()))
