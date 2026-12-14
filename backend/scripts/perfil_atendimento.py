"""Comandos da equipe sobre o perfil de atendimento das lojas (nao ha tela de admin).

    cd backend
    uv run python scripts/perfil_atendimento.py --listar
    uv run python scripts/perfil_atendimento.py --ver --email dono@loja.com
    uv run python scripts/perfil_atendimento.py --testar --email dono@loja.com [--teto-us 0.70] \
--confirmo-custo
    uv run python scripts/perfil_atendimento.py --aprovar --email dono@loja.com [--forcar]
    uv run python scripts/perfil_atendimento.py --recusar --email dono@loja.com --motivo "..."

Desde a aprovacao automatica (M19) o comando e a ferramenta de excecao: o teste automatico do
worker aprova ou recusa sozinho, e a equipe so cuida do que sobra.

`--listar` mostra as versoes em analise pela equipe (`em_revisao`, de todas as lojas: o teste
automatico falhou por culpa nossa duas vezes), com as tentativas e o motivo da falha; `--ver`
imprime as respostas do formulario (com o rapport), a situacao, as tentativas, se conta no limite
diario, o motivo da recusa, o texto exato que entra no prompt e o resumo do ultimo teste;
`--testar` roda os casos de passo (`evals/passo/casos/`) com o perfil (PAGO: mostra a estimativa e
so gasta com `--confirmo-custo`), grava o resultado na versao (nao decide) e resume por caso;
`--aprovar` aceita a versao em analise ou a recusada (a mais recente, mais nova que a aprovada em
uso) e so passa se ela foi testada, completa, com o controle do juiz ok e sem caso quebrado pelo
perfil (`--forcar` passa por cima); `--recusar` exige `--motivo` e aceita a versao em analise ou a
aprovada em uso (a aprovada anterior volta a valer). Roda na VPS, como o `liberar_loja.py` (mesmo
`.env`; o `evals/` vai no release).

Saida 0 ok; 1 bloqueado/reprovado (versao ou e-mail nao encontrado, aprovacao bloqueada, teste com
caso quebrado ou controle do juiz falho); 2 uso invalido ou sem chave do LLM; 3 falta confirmar
o custo; 4 estimativa ou gasto acima do teto (igual ao `evals.passo`). Usa o banco das settings
(`DATABASE_URL`) ou `--database-url`.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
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
    AprovacaoBloqueada,
    CasosPerfilEquipe,
    VersaoNaoEncontrada,
)
from app.domain.perfil_atendimento import (  # noqa: E402
    PerfilAtendimento,
    SituacaoPerfil,
    TransicaoPerfilInvalida,
    VersaoPerfil,
)
from app.domain.precos import PRECOS  # noqa: E402
from app.infra.relogio import RelogioParedeSistema  # noqa: E402
from app.infra.settings import get_settings  # noqa: E402
from evals.passo.caso import CasoPasso, carregar_casos  # noqa: E402
from evals.passo.estimativa import estimar_caso, estimar_controle  # noqa: E402
from evals.passo.runner import (  # noqa: E402
    ChaveAusente,
    FabricaLLM,
    fabrica_real,
    resolver_modelos,
)
from evals.passo.teste_perfil import TETO_PADRAO_US, ResultadoTestePerfil  # noqa: E402
from evals.passo.teste_perfil import (  # noqa: E402
    testar_perfil as rodar_teste_do_perfil,  # alias: o prefixo "test" confunde o pytest
)

FUSO = ZoneInfo("America/Sao_Paulo")
SEM_VALOR = "—"


def _teto(texto: str) -> Decimal:
    try:
        valor = Decimal(texto.replace(",", "."))
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError(f"valor invalido: {texto!r}") from exc
    if valor <= 0:
        raise argparse.ArgumentTypeError("o teto deve ser maior que zero")
    return valor


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Lista, vê, testa, aprova e recusa os perfis de atendimento das lojas."
    )
    acao = parser.add_mutually_exclusive_group(required=True)
    acao.add_argument(
        "--listar", action="store_true", help="versões em análise pela equipe, de todas as lojas"
    )
    acao.add_argument(
        "--ver", action="store_true", help="respostas, situação, prompt e último teste"
    )
    acao.add_argument("--testar", action="store_true", help="roda os casos com o perfil (pago)")
    acao.add_argument("--aprovar", action="store_true", help="o perfil passa a valer na loja")
    acao.add_argument(
        "--recusar",
        action="store_true",
        help="recusa a versão em análise ou a aprovada (exige --motivo)",
    )
    parser.add_argument("--email", default=None, help="e-mail do dono da loja")
    parser.add_argument("--motivo", default=None, help="com --recusar: o que está errado")
    parser.add_argument(
        "--forcar",
        action="store_true",
        help="com --aprovar: aprova mesmo sem teste, incompleto ou com caso quebrado",
    )
    parser.add_argument(
        "--teto-us",
        type=_teto,
        default=None,
        help=f"com --testar: teto de custo em US$ (padrão {TETO_PADRAO_US})",
    )
    parser.add_argument(
        "--confirmo-custo", action="store_true", help="com --testar: autoriza gastar (pago)"
    )
    parser.add_argument("--database-url", default=None)
    return parser


def analisar(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Le os argumentos e confere as combinacoes (erro de uso sai com codigo 2)."""
    parser = criar_parser()
    args = parser.parse_args(argv)
    if not args.listar and not args.email:
        parser.error("--email é obrigatório com --ver, --testar, --aprovar e --recusar")
    if args.recusar and not (args.motivo or "").strip():
        parser.error('--recusar exige --motivo "..."')
    if args.motivo is not None and not args.recusar:
        parser.error("--motivo só vale junto com --recusar")
    if args.forcar and not args.aprovar:
        parser.error("--forcar só vale junto com --aprovar")
    if (args.teto_us is not None or args.confirmo_custo) and not args.testar:
        parser.error("--teto-us e --confirmo-custo só valem junto com --testar")
    if args.teto_us is None:
        args.teto_us = TETO_PADRAO_US
    return args


# --- saida -------------------------------------------------------------------------------------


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


def _situacao_do_teste(teste: Mapping[str, Any] | None) -> str:
    if teste is None:
        return "não testada"
    quebrados = teste.get("quebrados") or []
    if quebrados:
        return f"quebrou {len(quebrados)} caso(s)"
    if teste.get("completo") is False or teste.get("controle_ok") is False:
        return "teste com ressalva"
    return "testada, sem caso quebrado"


def _motivo_da_falha(versao: VersaoPerfil) -> str:
    """Por que a versao foi parar na equipe: o que o teste gravou, ou nada (o testador falhou)."""
    teste = versao.teste
    if teste is None:
        return "sem resultado (erro do testador)"
    if teste.get("interrompido"):
        return str(teste["interrompido"])
    if teste.get("controle_ok") is False:
        return "controle do juiz falhou"
    if teste.get("completo") is False:
        return "teste incompleto"
    return _situacao_do_teste(teste)


def _imprimir_lista(
    achadas: Sequence[tuple[UUID, VersaoPerfil]], lojas: Mapping[UUID, ResumoLoja]
) -> None:
    if not achadas:
        print("Nenhuma versão em análise pela equipe.")
        return
    linhas = []
    for loja_id, versao in achadas:
        loja = lojas.get(loja_id)
        linhas.append(
            [
                loja.nome if loja else str(loja_id),
                (loja.email_dono if loja else None) or SEM_VALOR,
                f"v{versao.numero}",
                formatar_data(versao.criado_em),
                str(versao.tentativas_teste),
                _motivo_da_falha(versao),
            ]
        )
    print(
        _tabela(["Loja", "E-mail do dono", "Versão", "Enviada em", "Tentativas", "Falha"], linhas)
    )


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


def _imprimir_teste(teste: Mapping[str, Any] | None) -> None:
    print("Último teste:")
    if teste is None:
        print("  (ainda não testada: rode --testar)")
        return
    casos: Mapping[str, str] = teste.get("casos") or {}
    detalhes: Mapping[str, Mapping[str, Any]] = teste.get("detalhes") or {}
    for id_, classificacao in casos.items():
        motivo = (detalhes.get(id_) or {}).get("motivo")
        print(f"  {id_}: {classificacao}" + (f" ({motivo})" if motivo else ""))
    avisos_voz: Mapping[str, Sequence[str]] = teste.get("avisos_voz") or {}
    if avisos_voz:
        print("  Avisos de voz (não bloqueiam):")
        for id_, avisos in avisos_voz.items():
            for aviso in avisos:
                print(f"    - {id_}: {aviso}")
    for aviso in teste.get("avisos") or ():
        print(f"  Aviso: {aviso}")
    quebrados = teste.get("quebrados") or []
    print(f"  Quebrados pelo perfil: {_lista([str(q) for q in quebrados])}")
    controle = teste.get("controle_ok")
    print(
        "  Controle do juiz: "
        + ("ok" if controle else "FALHOU" if controle is False else "não rodou")
    )
    if teste.get("completo") is False:
        print(f"  Teste INCOMPLETO: {teste.get('interrompido') or 'parou antes do fim'}")
    elif "completo" in teste:
        print("  Teste completo: sim")
    custo = teste.get("custo_us")
    if custo is not None:
        print(f"  Custo: US$ {custo} (teto US$ {teste.get('teto_us', SEM_VALOR)})")


def _imprimir_ver(
    loja: ResumoLoja | None, estado_ativo: bool, versao: VersaoPerfil, vigente: VersaoPerfil | None
) -> None:
    if loja is not None:
        print(f"Loja: {loja.nome}")
        print(f"Dono: {loja.email_dono or SEM_VALOR}")
    print(f"Perfil ligado pela loja: {'sim' if estado_ativo else 'não'}")
    if vigente is not None and vigente.id != versao.id:
        print(f"Versão em uso: v{vigente.numero}")
    print(f"Versão: v{versao.numero}")
    print(f"Situação: {versao.situacao.value}")
    print(f"Enviada em: {formatar_data(versao.criado_em)}")
    print(f"Tentativas do teste automático: {versao.tentativas_teste}")
    print(f"Conta no limite diário: {'sim' if versao.conta_no_limite else 'não'}")
    if versao.motivo_recusa:
        print(f"Motivo da recusa: {versao.motivo_recusa}")
    print()
    _imprimir_respostas(versao)
    print()
    print("Texto que entra no prompt do agente:")
    perfil = PerfilAtendimento(respostas=versao.respostas)
    for linha in bloco_voz(perfil).splitlines():
        print(f"  | {linha}" if linha else "  |")
    print()
    _imprimir_teste(versao.teste)


# --- testar ------------------------------------------------------------------------------------


def _imprimir_estimativa(
    modelos: tuple[str, str, str], casos: Sequence[CasoPasso], teto: Decimal
) -> Decimal:
    modelo, _cliente, juiz = modelos
    estimativas = [estimar_caso(c, modelo, juiz) for c in casos]
    agente = sum((e.agente for e in estimativas), Decimal(0))
    avaliador = sum((e.juiz for e in estimativas), Decimal(0))
    controles = 2 * estimar_controle(juiz)
    total = agente + avaliador + controles
    print(
        "Estimativa de custo (teto, modo real; repetições e comparação com o padrão só se couberem)"
    )
    print(f"  casos: {len(casos)} (uma tentativa de cada)")
    print(f"  agente  ({modelo}): US$ {agente:.4f}")
    print(f"  juiz ({juiz}): US$ {avaliador:.4f} + 2 controles US$ {controles:.4f}")
    print(f"  total estimado: US$ {total:.4f}  (teto: US$ {teto})")
    return total


def _imprimir_resultado(resultado: ResultadoTestePerfil) -> None:
    print()
    print("Resultado por caso:")
    for caso in resultado.casos:
        extra = f" ({caso.motivo})" if caso.motivo and caso.classificacao.value != "ok" else ""
        print(f"  {caso.id}: {caso.classificacao.value}{extra}")
    if resultado.avisos_voz:
        print("Avisos de voz (não bloqueiam):")
        for id_, avisos in resultado.avisos_voz.items():
            for aviso in avisos:
                print(f"  - {id_}: {aviso}")
    for aviso in resultado.avisos_gerais:
        print(f"Aviso: {aviso}")
    print(f"Quebrados pelo perfil: {_lista(resultado.quebrados)}")
    controle = resultado.controle_ok
    print(
        "Controle do juiz: "
        + ("ok" if controle else "FALHOU" if controle is False else "não rodou")
    )
    print(f"Custo: US$ {resultado.custo_usd} (teto US$ {resultado.teto_usd})")
    if resultado.completo:
        print("Teste completo: sim")
    else:
        print(f"Teste INCOMPLETO: {resultado.interrompido}")


async def _testar(
    args: argparse.Namespace,
    equipe: CasosPerfilEquipe,
    loja_id: UUID,
    fabrica_llm: FabricaLLM | None,
    modelos: tuple[str, str, str] | None,
    casos_passo: Sequence[CasoPasso] | None,
) -> int:
    estado = await equipe.ver(loja_id)
    versao = estado.em_andamento
    if versao is None or versao.situacao is not SituacaoPerfil.EM_REVISAO:
        raise VersaoNaoEncontrada("A loja não tem versão em revisão")
    modelos = modelos or resolver_modelos(None, None, None)
    agente, _cliente, juiz = modelos  # o cliente simulado so existe na fumaca
    sem_preco = [m for m in dict.fromkeys((agente, juiz)) if m not in PRECOS]
    if sem_preco:
        print(
            "modelo sem preço cadastrado em app/domain/precos.py: " + ", ".join(sem_preco),
            file=sys.stderr,
        )
        return 2
    casos = list(casos_passo if casos_passo is not None else carregar_casos())
    estimado = _imprimir_estimativa(modelos, casos, args.teto_us)
    if estimado > args.teto_us:
        print(
            f"\nA estimativa (US$ {estimado:.4f}) passa do teto (US$ {args.teto_us}): nada foi "
            "executado. Use --teto-us maior.",
            file=sys.stderr,
        )
        return 4
    if not args.confirmo_custo:
        print("\nNada foi executado. Para rodar de verdade (pago), repita com --confirmo-custo.")
        return 3
    perfil = PerfilAtendimento(respostas=versao.respostas)
    try:
        resultado = await rodar_teste_do_perfil(
            perfil,
            fabrica_llm or fabrica_real,
            args.teto_us,
            casos=casos,
            modelos=modelos,
        )
    except ChaveAusente as exc:
        print(str(exc), file=sys.stderr)
        return 2
    await equipe.registrar_teste(versao.id, resultado.para_dict())
    _imprimir_resultado(resultado)
    if not resultado.completo:
        print("\nO teto de custo parou o teste: o resultado ficou gravado, mas incompleto.")
        return 4
    if resultado.quebrados or resultado.controle_ok is False:
        return 1
    return 0


# --- execucao ----------------------------------------------------------------------------------


async def rodar(
    args: argparse.Namespace,
    equipe: CasosPerfilEquipe,
    situacoes: Any,
    *,
    fabrica_llm: FabricaLLM | None = None,
    modelos: tuple[str, str, str] | None = None,
    casos: Sequence[CasoPasso] | None = None,
) -> int:
    """Executa a acao pedida. Devolve o codigo de saida (ver o topo do arquivo).

    `situacoes` e a porta de lojas do onboarding (`listar`, `por_email`); `fabrica_llm`,
    `modelos` e `casos` existem para os testes trocarem o LLM e o roteiro por falsos.
    """
    lojas = {loja.loja_id: loja for loja in await situacoes.listar()}
    try:
        if args.listar:
            _imprimir_lista(await equipe.listar_em_revisao(), lojas)
            return 0
        email = args.email.strip().lower()
        loja_id: UUID | None = await situacoes.por_email(email)
        if loja_id is None:
            print(f"Erro: nenhuma loja com o e-mail {email}.", file=sys.stderr)
            return 1
        if args.ver:
            estado = await equipe.ver(loja_id)
            versao = estado.em_andamento or estado.vigente
            if versao is None:
                raise VersaoNaoEncontrada("A loja não tem nenhuma versão de perfil")
            _imprimir_ver(lojas.get(loja_id), estado.ativo, versao, estado.vigente)
        elif args.testar:
            return await _testar(args, equipe, loja_id, fabrica_llm, modelos, casos)
        elif args.aprovar:
            aprovada = await equipe.aprovar(loja_id, forcar=args.forcar)
            print(f"Versão v{aprovada.numero} de {email} aprovada: o perfil passa a valer.")
        else:
            recusada = await equipe.recusar(loja_id, args.motivo)
            print(f"Versão v{recusada.numero} de {email} recusada: {recusada.motivo_recusa}")
    except VersaoNaoEncontrada as exc:
        print(f"Erro: {exc}.", file=sys.stderr)
        return 1
    except AprovacaoBloqueada as exc:
        print(
            f"Aprovação bloqueada: {exc}. Para aprovar mesmo assim, use --forcar.", file=sys.stderr
        )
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
                # Os codigos != 0 nao escrevem nada, exceto o --testar, que grava o resultado
                # (inclusive quebrado ou incompleto: o gasto ja aconteceu e o --aprovar o le).
                await session.commit()
                return codigo
            except BaseException:
                await session.rollback()
                raise
    finally:
        await engine.dispose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(executar()))
