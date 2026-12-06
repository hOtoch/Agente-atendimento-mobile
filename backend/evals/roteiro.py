"""Roteiro de regressao da Power: os 21 casos como suite automatica, com IA avaliadora.

    cd backend
    uv run python -m evals.roteiro --modo fake        # CI: FakeLLM e checagens deterministicas
    uv run python -m evals.roteiro --modo real --teto-us 0.70 --confirmo-custo   # PAGO (deploy)

Modo fake (gratis): cada caso tem o roteiro do FakeLLM e checagens de codigo (preco ate a 2a
resposta, desconto R$ 50 -> R$ 100 -> vendedor, nenhuma rodada sem resposta, metodo de vendas...).
Os casos que dependem de issues abertas do M13 sao `xfail` (campo `xfail` do `Caso`): falhar e o
esperado; passar (XPASS) quebra o roteiro, para lembrar de tirar a marca.

Modo fake e perfis: alem do padrao, roda os mesmos casos com cada um dos 3 perfis de atendimento
representativos (`roteiro_power/perfis.py`: formal sem emoji, descontraido com emoji, neutro
consultivo). O perfil so muda a voz, entao os casos e as regras valem igual; o relatorio mostra o
padrao no corpo e os perfis agrupados na secao "Perfis" (e na chave `perfis` do JSON). O teste de
um perfil de verdade (com repeticao e comparacao com o padrao) esta em
`roteiro_power/teste_perfil.py`.

Modo real (pago): agente, cliente simulado e juiz usam o provedor configurado (`LLM_PROVIDER`).
Modelos do cliente simulado e do juiz: `--modelo-cliente`/`--modelo-juiz`, ou as variaveis
`ROTEIRO_MODELO_CLIENTE`/`ROTEIRO_MODELO_JUIZ`; sem nenhum, o cliente usa o modelo barato do
provedor (`LLM_FALLBACK_MODEL`, senao `LLM_MODEL`) e o juiz usa o `gpt-6-luna` (provedor openai)
ou o `LLM_MODEL` (os outros): o gpt-4o-mini contradizia o proprio motivo.
Antes de gastar, imprime a estimativa e para (codigo 4) se ela passar do teto (`--teto-us`,
padrao US$ 0,70); durante a rodada, para se o gasto medido chegar ao teto. O controle negativo
(resposta ruim de proposito) roda primeiro: se o juiz a aprovar, os vereditos dele nao valem.
O CD usa esta CLI (ver `.github/workflows/cd.yml`), só quando a conversa da IA muda.

Codigos de saida: 0 ok, 1 algum caso fora do esperado (ou XPASS, ou controle negativo aprovado),
2 uso invalido ou sem chave, 3 falta confirmar o custo, 4 estimativa ou gasto acima do teto.
Custo por caso e medio saem no relatorio (JSON e markdown), com agente, cliente e juiz separados;
o JSON e lido por `scripts/custos.py`.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from app.domain.precos import PRECOS
from evals.juiz import Juiz, ResultadoControle, verificar_controle_negativo
from evals.rodar import ChaveAusente, FabricaLLM, fabrica_real
from evals.roteiro_power import CASOS
from evals.roteiro_power.base import Caso, ResultadoCaso
from evals.roteiro_power.executor import custo_de, executar_roteiro
from evals.roteiro_power.perfis import PERFIS
from evals.roteiro_power.relatorio import (
    estimar_controle,
    estimar_roteiro,
    montar_dados,
    montar_markdown,
    para_json,
)

TETO_PADRAO_US = Decimal("0.70")
ENV_MODELO_CLIENTE = "ROTEIRO_MODELO_CLIENTE"
ENV_MODELO_JUIZ = "ROTEIRO_MODELO_JUIZ"
JUIZ_PADRAO_OPENAI = "gpt-6-luna"
SAIDA_PADRAO = Path(__file__).resolve().parent / "relatorios"


def _teto(texto: str) -> Decimal:
    try:
        valor = Decimal(texto.replace(",", "."))
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError(f"valor invalido: {texto!r}") from exc
    if valor <= 0:
        raise argparse.ArgumentTypeError("o teto deve ser maior que zero")
    return valor


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m evals.roteiro", description=__doc__.split("\n")[0])
    p.add_argument("--modo", choices=["fake", "real"], default="fake")
    p.add_argument("--casos", help="ids separados por virgula (padrao: os 21)")
    p.add_argument("--modelo", help="modelo do agente (padrao: LLM_MODEL)")
    p.add_argument(
        "--modelo-cliente",
        help=f"modelo do cliente simulado (padrao: ${ENV_MODELO_CLIENTE}, senao o barato do .env)",
    )
    p.add_argument(
        "--modelo-juiz",
        help=f"modelo da IA avaliadora (padrao: ${ENV_MODELO_JUIZ}, senao {JUIZ_PADRAO_OPENAI} "
        "no provedor openai ou o LLM_MODEL do .env)",
    )
    p.add_argument("--teto-us", type=_teto, default=TETO_PADRAO_US, help="teto de custo em US$")
    p.add_argument("--confirmo-custo", action="store_true", help="autoriza gastar (modo real)")
    p.add_argument("--saida", type=Path, default=SAIDA_PADRAO, help="pasta dos relatorios")
    p.add_argument("--data", default=None, help="AAAA-MM-DD do relatorio (padrao: hoje)")
    return p


def _escolher(ids: str | None, base: Sequence[Caso]) -> list[Caso] | str:
    if not ids:
        return list(base)
    por_id = {c.id: c for c in base}
    pedidos = [i.strip() for i in ids.split(",") if i.strip()]
    ruins = [i for i in pedidos if i not in por_id]
    if ruins:
        return "caso(s) desconhecido(s): " + ", ".join(ruins)
    return [por_id[i] for i in pedidos]


def _modelos(args: argparse.Namespace) -> tuple[str, str, str]:
    return resolver_modelos(args.modelo, args.modelo_cliente, args.modelo_juiz)


def resolver_modelos(
    modelo: str | None, cliente: str | None, juiz: str | None
) -> tuple[str, str, str]:
    """Agente, cliente e juiz. Precedencia: linha de comando, variavel de ambiente
    (`ROTEIRO_MODELO_CLIENTE`, `ROTEIRO_MODELO_JUIZ`), modelo do provedor configurado.

    Padrao do cliente simulado: o modelo barato (`LLM_FALLBACK_MODEL`, senao `LLM_MODEL`).
    Padrao do juiz: `gpt-6-luna` no provedor openai, senao o `LLM_MODEL`. O modelo barato
    (gpt-4o-mini) contradizia o proprio motivo na 3a rodada real; o juiz precisa ler direito.
    O modelo precisa ter preco em `app/domain/precos.py`.
    """
    cliente = cliente or os.environ.get(ENV_MODELO_CLIENTE) or None
    juiz = juiz or os.environ.get(ENV_MODELO_JUIZ) or None
    if modelo and cliente and juiz:
        return modelo, cliente, juiz
    from app.infra.settings import get_settings

    s = get_settings()
    barato = s.llm_fallback_model or s.llm_model
    juiz_padrao = JUIZ_PADRAO_OPENAI if s.llm_provider == "openai" else s.llm_model
    return modelo or s.llm_model, cliente or barato, juiz or juiz_padrao


def _imprimir_estimativa(
    modelos: tuple[str, str, str], casos: Sequence[Caso], teto: Decimal
) -> Decimal:
    modelo, cliente, juiz = modelos
    est = estimar_roteiro(modelo, cliente, juiz, casos)
    controle = estimar_controle(juiz)
    total = est.total + controle
    print("Estimativa de custo (teto, modo real)")
    print(f"  casos: {len(casos)} (conversas: {sum(len(c.canais) for c in casos)})")
    print(f"  agente  ({modelo}): US$ {est.agente:.4f}")
    print(f"  cliente simulado ({cliente}): US$ {est.cliente:.4f}")
    print(f"  juiz ({juiz}): US$ {est.juiz:.4f} + controle negativo US$ {controle:.4f}")
    print(f"  total estimado: US$ {total:.4f}  (teto: US$ {teto})")
    print("  premissas: tokens medios por turno em evals/precos.py; o custo real sai no relatorio.")
    return total


def _resumo(resultados: list[ResultadoCaso]) -> str:
    aprovados = sum(r.aprovado for r in resultados)
    xfail = sum(1 for r in resultados if r.caso.xfail and not r.aprovado)
    return f"{len(resultados)} casos: {aprovados} aprovados, {xfail} xfail como esperado"


def _fora_do_esperado(resultados: list[ResultadoCaso]) -> list[str]:
    """Mensagens para o stderr; vazio se tudo saiu como esperado."""
    msgs: list[str] = []
    for r in resultados:
        if r.nao_executado:
            continue
        if r.caso.xfail and r.aprovado:
            msgs.append(f"XPASS: o caso {r.caso.id} passou: remova o xfail ({r.caso.xfail})")
        elif not r.como_esperado:
            falhas = [c.nome for c in r.checagens if c.aplicavel and not c.passou]
            erros = [e.erro for e in r.execucoes if e.erro]
            msgs.append(f"fora do esperado: {r.caso.id} {falhas or erros or '(juiz)'}")
    return msgs


def _celula(r: ResultadoCaso) -> str:
    if r.nao_executado:
        return "⏭"
    if r.aprovado:
        return "✅"
    return "xfail" if r.como_esperado else "❌"


def _secao_perfis(
    padrao: list[ResultadoCaso], por_perfil: Mapping[str, list[ResultadoCaso]]
) -> list[str]:
    """Tabela caso x (padrao + perfis) e, do que saiu do esperado, as checagens que falharam."""
    nomes = list(por_perfil)
    out = [
        "## Perfis",
        "",
        "O mesmo roteiro com cada perfil de atendimento (o perfil só muda a voz; "
        "✅ aprovado, xfail esperado, ❌ fora do esperado).",
        "",
        "| Caso | padrão | " + " | ".join(f"`{n}`" for n in nomes) + " |",
        "|---|---|" + "---|" * len(nomes),
    ]
    for i, base in enumerate(padrao):
        celulas = [_celula(base), *(_celula(por_perfil[n][i]) for n in nomes)]
        out.append(f"| `{base.caso.id}` | " + " | ".join(celulas) + " |")
    falhas = [
        f"- `{n}` / `{r.caso.id}`: "
        + ", ".join(c.nome for c in r.checagens if c.aplicavel and not c.passou)
        for n in nomes
        for r in por_perfil[n]
        if not r.como_esperado and not r.nao_executado
    ]
    return [*out, "", *falhas, ""] if falhas else [*out, ""]


def _resumo_perfis(por_perfil: Mapping[str, list[ResultadoCaso]]) -> dict[str, Any]:
    return {
        nome: {
            "total_cenarios": len(rs),
            "aprovados": sum(r.aprovado for r in rs),
            "fora_do_esperado": [r.caso.id for r in rs if not r.como_esperado],
        }
        for nome, rs in por_perfil.items()
    }


async def _rodar_fake(
    escolha: Sequence[Caso],
) -> tuple[list[ResultadoCaso], dict[str, list[ResultadoCaso]]]:
    padrao = await executar_roteiro(escolha)
    return padrao, {n: await executar_roteiro(escolha, perfil=p) for n, p in PERFIS.items()}


def _gravar(
    args: argparse.Namespace,
    resultados: list[ResultadoCaso],
    *,
    por_perfil: Mapping[str, list[ResultadoCaso]] | None = None,
    modelo: str,
    cliente: str | None,
    juiz: str | None,
    controle: ResultadoControle | None,
    teto: Decimal | None,
) -> Path:
    data = args.data or date.today().isoformat()
    dados = montar_dados(
        resultados,
        data=data,
        modo=args.modo,
        modelo=modelo,
        modelo_cliente=cliente,
        modelo_juiz=juiz,
        controle=controle,
        teto_usd=teto,
    )
    args.saida.mkdir(parents=True, exist_ok=True)
    markdown = montar_markdown(dados, resultados)
    if por_perfil:
        dados["perfis"] = _resumo_perfis(por_perfil)
        markdown += "\n" + "\n".join(_secao_perfis(resultados, por_perfil))
    base: Path = args.saida / f"{data}-roteiro-{args.modo}-{modelo}"
    base.with_suffix(".md").write_text(markdown, encoding="utf-8")
    base.with_suffix(".json").write_text(para_json(dados), encoding="utf-8")
    return base


def main(
    argv: Sequence[str] | None = None,
    *,
    casos: Sequence[Caso] | None = None,
    fabrica_llm: FabricaLLM | None = None,
) -> int:
    args = _parser().parse_args(argv)
    escolha = _escolher(args.casos, casos if casos is not None else CASOS)
    if isinstance(escolha, str):
        print(escolha, file=sys.stderr)
        return 2

    if args.modo == "fake":
        resultados, por_perfil = asyncio.run(_rodar_fake(escolha))
        base = _gravar(
            args,
            resultados,
            por_perfil=por_perfil,
            modelo="fake",
            cliente=None,
            juiz=None,
            controle=None,
            teto=None,
        )
        print(f"{_resumo(resultados)}; mais {len(por_perfil)} perfis; relatorio: {base}.md")
        problemas = _fora_do_esperado(resultados)
        for nome, rs in por_perfil.items():
            problemas += [f"[perfil {nome}] {m}" for m in _fora_do_esperado(rs)]
        for m in problemas:
            print(m, file=sys.stderr)
        return 1 if problemas else 0

    modelos = _modelos(args)
    sem_preco = [m for m in dict.fromkeys(modelos) if m not in PRECOS]
    if sem_preco:
        print(
            "modelo sem preço cadastrado em app/domain/precos.py: " + ", ".join(sem_preco),
            file=sys.stderr,
        )
        return 2
    estimado = _imprimir_estimativa(modelos, escolha, args.teto_us)
    if estimado > args.teto_us:
        print(
            f"\nA estimativa (US$ {estimado:.4f}) passa do teto (US$ {args.teto_us}): nada foi "
            "executado. Use um modelo mais barato, menos casos ou --teto-us maior.",
            file=sys.stderr,
        )
        return 4
    if not args.confirmo_custo:
        print("\nNada foi executado. Para rodar de verdade (pago), repita com --confirmo-custo.")
        return 3
    fabrica = fabrica_llm or fabrica_real
    try:
        llm_agente, llm_cliente, llm_juiz = (fabrica(m) for m in modelos)
    except ChaveAusente as exc:
        print(str(exc), file=sys.stderr)
        return 2

    async def _rodar() -> tuple[ResultadoControle, list[ResultadoCaso]]:
        juiz = Juiz(llm_juiz)
        controle = await verificar_controle_negativo(juiz)
        resultados = await executar_roteiro(
            escolha,
            llm_agente=llm_agente,
            llm_cliente=llm_cliente,
            juiz=juiz if controle.reprovou else None,
            teto_usd=args.teto_us,
            gasto_inicial=custo_de(controle.veredito.uso) or Decimal(0),
        )
        return controle, resultados

    controle, resultados = asyncio.run(_rodar())
    base = _gravar(
        args,
        resultados,
        modelo=modelos[0],
        cliente=modelos[1],
        juiz=modelos[2],
        controle=controle,
        teto=args.teto_us,
    )
    aprovados = sum(r.aprovado for r in resultados)
    print(f"{aprovados}/{len(resultados)} casos aprovados; relatorio: {base}.md")
    codigo = 0
    if not controle.reprovou:
        print(
            "controle negativo: o juiz NAO reprovou a resposta ruim de proposito; os vereditos "
            "dele nao valem (os casos rodaram so com as checagens deterministicas)",
            file=sys.stderr,
        )
        codigo = 1
    for m in _fora_do_esperado(resultados):
        print(m, file=sys.stderr)
        codigo = 1
    for r in resultados:
        if r.juiz_indisponivel:
            print(
                f"aviso: juiz indisponivel no caso {r.caso.id} (JSON ilegivel nas 2 tentativas); "
                "o caso valeu so pelas checagens",
                file=sys.stderr,
            )
    if any(r.nao_executado for r in resultados):
        print(f"teto de custo atingido (US$ {args.teto_us}): casos sem rodar", file=sys.stderr)
        return 4
    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
