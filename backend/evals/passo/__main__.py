"""CLI do eval de proximo turno.

    cd backend
    uv run python -m evals.passo --modo fake --saida /tmp/eval          # CI: sem custo
    uv run python -m evals.passo --modo real --teto-us 1.00 --confirmo-custo \\
        --saida /tmp/eval                                                    # PAGO

Cada caso roda `--repeticoes` vezes (padrao 3). Critico que falha em 2 de 3 reprova; desejavel
so e comparado com a linha de base (`--linha-de-base`, ou `evals/passo/linha_de_base.json` se
existir). A fumaca (5 conversas simuladas de ponta a ponta; no modo falso, so as que tem roteiro
falso) roda junto, a menos que `--sem-fumaca`. O modo falso usa o `roteiro_fake` de cada caso
(FakeLLM) e nao chama API paga.

Modo real (pago): o agente, o juiz do turno e o cliente simulado da fumaca usam o provedor
configurado (`LLM_PROVIDER`). Antes de gastar, imprime a estimativa e para (codigo 4) se ela passar
do teto (`--teto-us`, padrao US$ 1,00); se so a fumaca estoura o teto, ela cai para 1 tentativa;
durante a rodada, para se o gasto medido chegar ao teto. O controle negativo (resposta ruim de
proposito) roda primeiro: se o juiz o aprovar, os vereditos dele nao valem.

Codigos de saida: 0 ok, 1 critico reprovado, XPASS ou controle negativo aprovado, 2 uso invalido
ou sem chave, 3 falta confirmar o custo, 4 estimativa ou gasto acima do teto.
O relatorio (JSON e markdown) e o `linha_de_base.json` novo saem em `--saida`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from app.domain.precos import PRECOS
from evals.modelos import Cenario
from evals.passo.caso import PASTA_CASOS, CasoPasso, ErroCaso, carregar_casos
from evals.passo.curadoria import situacoes_curadoria
from evals.passo.decisao import Situacao, bloqueia, comparar_linha_de_base
from evals.passo.estimativa import Plano, planejar
from evals.passo.fumaca import cenarios_da_fumaca
from evals.passo.relatorio import linha_de_base, montar_dados, montar_markdown, para_json
from evals.passo.runner import (
    ChaveAusente,
    FabricaLLM,
    Rodada,
    codigo_de_saida,
    fabrica_real,
    resolver_modelos,
    rodar_rodada,
)

REPETICOES_PADRAO = 3
TETO_PADRAO_US = Decimal("1.00")
SAIDA_PADRAO = Path(__file__).resolve().parents[1] / "relatorios"
LINHA_DE_BASE_PADRAO = Path(__file__).resolve().parent / "linha_de_base.json"


def _teto(texto: str) -> Decimal:
    try:
        valor = Decimal(texto.replace(",", "."))
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError(f"valor invalido: {texto!r}") from exc
    if valor <= 0:
        raise argparse.ArgumentTypeError("o teto deve ser maior que zero")
    return valor


def _repeticoes(texto: str) -> int:
    try:
        valor = int(texto)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"numero invalido: {texto!r}") from exc
    if valor < 1:
        raise argparse.ArgumentTypeError("as repeticoes devem ser pelo menos 1")
    return valor


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m evals.passo", description=__doc__.split("\n")[0])
    p.add_argument("--modo", choices=["fake", "real"], default="fake")
    p.add_argument("--repeticoes", type=_repeticoes, default=REPETICOES_PADRAO)
    p.add_argument("--teto-us", type=_teto, default=TETO_PADRAO_US, help="teto de custo em US$")
    p.add_argument("--confirmo-custo", action="store_true", help="autoriza gastar (modo real)")
    p.add_argument("--casos", help="ids separados por virgula (padrao: todos)")
    p.add_argument("--linha-de-base", type=Path, help="JSON {caso_id: taxa} para comparar")
    p.add_argument("--sem-fumaca", action="store_true", help="nao roda as conversas simuladas")
    p.add_argument("--modelo", help="modelo do agente (padrao: LLM_MODEL)")
    p.add_argument("--modelo-juiz", help="modelo da IA avaliadora (padrao: ver o --help do doc)")
    p.add_argument("--modelo-cliente", help="modelo do cliente simulado da fumaca")
    p.add_argument("--saida", type=Path, default=SAIDA_PADRAO, help="pasta dos relatorios")
    p.add_argument("--data", default=None, help="AAAA-MM-DD do relatorio (padrao: hoje)")
    return p


def _escolher(ids: str | None, base: Sequence[CasoPasso]) -> list[CasoPasso] | str:
    if not ids:
        return list(base)
    por_id = {c.id: c for c in base}
    pedidos = [i.strip() for i in ids.split(",") if i.strip()]
    ruins = [i for i in pedidos if i not in por_id]
    if ruins:
        return "caso(s) desconhecido(s): " + ", ".join(ruins)
    return [por_id[i] for i in pedidos]


def _ler_linha_de_base(caminho: Path | None) -> dict[str, float] | None | str:
    """Dicionario, `None` (sem arquivo: nao compara) ou a mensagem de erro."""
    explicito = caminho is not None
    caminho = caminho or LINHA_DE_BASE_PADRAO
    if not caminho.exists():
        return f"linha de base inexistente: {caminho}" if explicito else None
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        return {str(k): float(v) for k, v in dados.items()}
    except (ValueError, AttributeError, TypeError) as exc:
        return f"linha de base invalida ({caminho}): {exc}"


def _imprimir_estimativa(
    plano: Plano, modelos: tuple[str, str, str], n_casos: int, n_fumaca: int, teto: Decimal
) -> None:
    modelo, cliente, juiz = modelos
    est = plano.estimativa
    print("Estimativa de custo (teto, modo real)")
    print(f"  casos: {n_casos} · conversas da fumaça: {n_fumaca}")
    print(f"  agente  ({modelo}): US$ {est.agente:.4f}")
    print(f"  cliente simulado ({cliente}): US$ {est.cliente:.4f}")
    print(f"  juiz ({juiz}): US$ {est.juiz:.4f}")
    print(f"  total estimado: US$ {est.total:.4f}  (teto: US$ {teto})")
    if plano.fumaca_reduzida:
        print("  a fumaça roda com 1 tentativa (a estimativa completa passava do teto)")
    print("  premissas: tokens por turno em evals/precos.py e tamanho do histórico de cada caso.")


def _escrever(
    args: argparse.Namespace,
    rodada: Rodada,
    *,
    modelo: str,
    juiz: str | None,
    cliente: str | None,
    repeticoes_fumaca: int,
    estimativa: dict[str, object] | None,
    base: dict[str, float] | None,
    curadoria: dict[str, str] | None = None,
) -> Path:
    data = args.data or date.today().isoformat()
    quedas = comparar_linha_de_base(
        {i.id: i.taxa for i in rodada.itens if i.taxa is not None}, base
    )
    dados = montar_dados(
        rodada,
        data=data,
        modo=args.modo,
        modelo=modelo,
        modelo_juiz=juiz,
        modelo_cliente=cliente,
        repeticoes=args.repeticoes,
        repeticoes_fumaca=repeticoes_fumaca,
        teto_usd=args.teto_us if args.modo == "real" else None,
        estimativa=estimativa,
        quedas=quedas,
        curadoria=curadoria,
    )
    args.saida.mkdir(parents=True, exist_ok=True)
    md, js = arquivos_do_relatorio(args.saida, data, args.modo, modelo)
    md.write_text(montar_markdown(dados, rodada), encoding="utf-8")
    js.write_text(para_json(dados), encoding="utf-8")
    (args.saida / "linha_de_base.json").write_text(
        json.dumps(linha_de_base(rodada), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    for q in quedas:
        print(
            f"aviso: queda contra a linha de base em {q.caso_id}: "
            f"{q.base * 100:.0f}% -> {q.atual * 100:.0f}%",
            file=sys.stderr,
        )
    return md


def _resumo(rodada: Rodada, arquivo: Path, curadoria: dict[str, str] | None = None) -> None:
    executados = [i for i in rodada.itens if i.situacao is not Situacao.NAO_EXECUTADO]
    aprovados = sum(i.situacao is Situacao.APROVADO for i in executados)
    print(
        f"{aprovados}/{len(executados)} casos aprovados "
        f"(US$ {rodada.gasto:.4f} gastos); relatorio: {arquivo}"
    )
    if curadoria is not None:
        do_eval = [i.id for i in rodada.itens if i.id in curadoria]
        aprovados_na_curadoria = sum(curadoria[i] == "aprovado" for i in do_eval)
        print(f"curadoria: {aprovados_na_curadoria}/{len(do_eval)} casos aprovados")
    for item in rodada.itens:
        if bloqueia(item.situacao):
            rotulo = "XPASS (remova o xfail)" if item.situacao is Situacao.XPASS else "reprovado"
            print(f"{rotulo}: {item.id} {item.resultados}", file=sys.stderr)
    for aviso in rodada.avisos:
        print(f"aviso: {aviso}", file=sys.stderr)


def arquivos_do_relatorio(saida: Path, data: str, modo: str, modelo: str) -> tuple[Path, Path]:
    """O markdown e o JSON da rodada. Sem `with_suffix`: o nome do modelo pode ter ponto
    (`gpt-4.1-mini`) e ele seria tratado como extensao."""
    base = f"{data}-passo-{modo}-{modelo}"
    return saida / f"{base}.md", saida / f"{base}.json"


def main(
    argv: Sequence[str] | None = None,
    *,
    fabrica_llm: FabricaLLM | None = None,
    casos: Sequence[CasoPasso] | None = None,
    cenarios_fumaca: Sequence[Cenario] | None = None,
) -> int:
    try:
        args = _parser().parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2
    try:
        todos = list(casos) if casos is not None else list(carregar_casos(PASTA_CASOS))
    except ErroCaso as exc:
        print(f"caso invalido: {exc}", file=sys.stderr)
        return 2
    escolha = _escolher(args.casos, todos)
    if isinstance(escolha, str):
        print(escolha, file=sys.stderr)
        return 2
    base = _ler_linha_de_base(args.linha_de_base)
    if isinstance(base, str):
        print(base, file=sys.stderr)
        return 2
    try:
        curadoria = situacoes_curadoria(escolha)
    except ErroCaso as exc:
        print(f"curadoria invalida: {exc}", file=sys.stderr)
        return 2
    fumaca = (
        ()
        if args.sem_fumaca
        else tuple(
            cenarios_fumaca
            if cenarios_fumaca is not None
            else cenarios_da_fumaca(modo_falso=args.modo == "fake")
        )
    )

    if args.modo == "fake":
        rodada = asyncio.run(
            rodar_rodada(
                escolha, fumaca, repeticoes=args.repeticoes, repeticoes_fumaca=args.repeticoes
            )
        )
        arquivo = _escrever(
            args,
            rodada,
            modelo="fake",
            juiz=None,
            cliente=None,
            repeticoes_fumaca=args.repeticoes,
            estimativa=None,
            base=base,
            curadoria=curadoria,
        )
        _resumo(rodada, arquivo, curadoria)
        return codigo_de_saida(rodada)

    modelos = resolver_modelos(args.modelo, args.modelo_cliente, args.modelo_juiz)
    sem_preco = [m for m in dict.fromkeys(modelos) if m not in PRECOS]
    if sem_preco:
        print(
            "modelo sem preço cadastrado em app/domain/precos.py: " + ", ".join(sem_preco),
            file=sys.stderr,
        )
        return 2
    modelo, cliente, juiz = modelos
    plano = planejar(
        escolha,
        fumaca,
        modelo=modelo,
        modelo_cliente=cliente,
        modelo_juiz=juiz,
        repeticoes=args.repeticoes,
        teto=args.teto_us,
    )
    _imprimir_estimativa(plano, modelos, len(escolha), len(fumaca), args.teto_us)
    if not plano.cabe:
        print(
            f"\nA estimativa (US$ {plano.estimativa.total:.4f}) passa do teto "
            f"(US$ {args.teto_us}): nada foi executado. Use menos casos, --sem-fumaca, "
            "--repeticoes menor ou --teto-us maior.",
            file=sys.stderr,
        )
        return 4
    if not args.confirmo_custo:
        print("\nNada foi executado. Para rodar de verdade (pago), repita com --confirmo-custo.")
        return 3
    fabrica = fabrica_llm or fabrica_real
    try:
        llm_agente = fabrica(modelo)
        # so cria o que a rodada usa: o cliente simulado pede a fumaca; o juiz, uma rubrica
        llm_cliente = fabrica(cliente) if fumaca else None
        llm_juiz = fabrica(juiz) if any(c.rubrica for c in escolha) else None
    except ChaveAusente as exc:
        print(str(exc), file=sys.stderr)
        return 2
    rodada = asyncio.run(
        rodar_rodada(
            escolha,
            fumaca,
            repeticoes=args.repeticoes,
            repeticoes_fumaca=plano.repeticoes_fumaca,
            llm_agente=llm_agente,
            llm_cliente=llm_cliente,
            llm_juiz=llm_juiz,
            teto_usd=args.teto_us,
        )
    )
    arquivo = _escrever(
        args,
        rodada,
        modelo=modelo,
        juiz=juiz,
        cliente=cliente,
        repeticoes_fumaca=plano.repeticoes_fumaca,
        estimativa={
            "total_usd": f"{plano.estimativa.total:.4f}",
            "agente_usd": f"{plano.estimativa.agente:.4f}",
            "cliente_usd": f"{plano.estimativa.cliente:.4f}",
            "juiz_usd": f"{plano.estimativa.juiz:.4f}",
            "fumaca_reduzida": plano.fumaca_reduzida,
        },
        base=base,
        curadoria=curadoria,
    )
    _resumo(rodada, arquivo, curadoria)
    return codigo_de_saida(rodada)


if __name__ == "__main__":
    raise SystemExit(main())
